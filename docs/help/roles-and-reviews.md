# Who does what: roles and reviews

Your team's guide to working in the web app. It covers what each role is asked to sign off on, what
you are *not* expected to judge, and the handful of things everyone should watch for.

> **The short version.** Someone raises a request. The agents read your code and write a plan; a
> developer's Claude Code writes the code, and it all lands back in the app. At a few points they stop and ask a person. This page is about
> those points: who gets asked, what they're deciding, and what happens after they click.

New here? Start with [connecting your code and your cloud](connect-your-repo-and-cloud.md).

---

## How work flows

### What actually happens between "raise a request" and "done"?

You describe what you want in **New request**. The agents read your code and write a plan; a
developer writes the code with Claude Code, and the result comes back into the app for review. Along
the way they pause and put a decision in the right person's **Inbox** —
never a generic queue. Work waits there until a person acts; nothing merges or deploys on its own.

On a new request the sign-offs happen **one at a time**: only the step whose turn it is appears in an Inbox, and the request page lists the steps still ahead as "Waiting for …" with no buttons. When a step is signed, the next one opens. You can decide straight from the Inbox card or open the request first. An org admin can also close a request that will never finish — **Close this request** at the bottom of the request page, with a reason.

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
| **Inbox** | Decisions waiting for *you* — each card names the request and opens it, where you decide |
| **Activity** | Everything the agents have done, with filters |
| **Product** | What we know about your product, your repositories, and the steps to build that picture |
| **Agents** | What each agent does, whether it is running (an admin can turn one off), and its recent results |
| **Sessions** | What was learned in each piece of work, for you to read and correct |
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

Yes, one: **SRE / ops** is assigned once for the whole organization and applies to everything, since
operability doesn't change from feature to feature. Every other role is assigned per piece of work.

---

## The nine roles

What you're asked, and what you can safely leave to someone else:

| Role | You sign off on | You're not expected to judge |
|---|---|---|
| **Business stakeholder** | Is this worth building? | Technical feasibility; test adequacy |
| **Product manager** | Does the plan match the intent? | Architecture; look and behaviour |
| **Domain expert** | The business terms and edge cases | Scope and priority; architecture |
| **Tech lead** | The risks, and anything flagged as far-reaching | Architecture decisions; deployment |
| **QA / test owner** | Are the tests good enough? | Scope and priority; architecture |
| **Architect** | The building blocks and how they fit | Deployment; the non-negotiable rules |
| **UX designer** | The intended look and behaviour — and the change that was produced | Whether the plan matches intent; tests |
| **SRE / ops** | How it is deployed and whether it will run well; any proposed cloud change | Feature scope; test adequacy |
| **Security / compliance** | The rules this work must not break | Feature scope; architecture |

These are the normal boundaries, not hard walls — every team has exceptions, and nothing stops you
from raising a concern outside your row. Say it in a note rather than staying silent.

### What each role should look out for

- **Business stakeholder** — you are the go/no-go on *whether this is worth doing*. The cheapest
  place to stop unnecessary work is here, before anything is built.
- **Product manager** — check the plan against what was actually asked for, not against what you'd
  have written. You may also get clarifying questions mid-planning; answering quickly unblocks the
  run immediately.
- **Domain expert** — you're the last line on business rules and awkward edge cases. If a term is
  used loosely, fix the wording now; it propagates into everything downstream.
- **Tech lead** — you see escalations on far-reaching changes. Look at what else touches the same
  code, not just the change itself.
- **QA / test owner** — judge the *evidence*, not the intent. Thin tests that pass are the thing to
  send back.
- **Architect** — you're asked when the shape of the system would change. Watch for a change that
  quietly introduces a new dependency between parts that were separate.
- **UX designer** — you get **two** distinct asks: the intended look and behaviour *before* the
  build, and the actual change *after* it. Approving the second is what releases the change to be
  merged; sending it back leaves it unmerged as a draft.
- **SRE / ops** — you gate every proposed cloud change. The agents only ever *propose* commands;
  nothing runs against your cloud without a person running it.
- **Security / compliance** — you're asked when a piece of work names security rules it must not
  break. You're signing the constraints, not reviewing the architecture.

---

## Making a decision

### What do the buttons actually do?

Six choices, and the app tells you the consequence beside each one:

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

You can raise urgency on an item, but you must say why, and you can't raise it on your own request.
It's a signal to colleagues, not an automatic escalation.

### What if I genuinely can't judge something?

Say so rather than approving to clear the queue — use **Send back** with your reason, or ask your
admin to assign the role to someone better placed. A sign-off nobody understood is worse than a
delay.

### What does "Out of date" on an item mean?

Something it depended on changed after it was signed, so the earlier sign-off no longer covers what
is there now. It's shown so a person can look again — **nothing is blocked automatically, and
nothing is un-signed behind your back.** Open it, check what moved, and sign again if it's still
fine.

### Can I see what a decision depends on?

Yes — **What depends on it** shows what's downstream of the item in front of you, and you can expand
the exact technical detail of a change if you want it. Non-technical reviewers can stay on the plain
summary; it's the same decision either way.

### Do I need to supply documents?

Only if your team wants to. If a piece of work expects something your team doesn't produce — a
formal design, say — you can mark it as not applicable with a short reason. **Nothing fails or
blocks**; the work simply carries a visible note explaining why, for whoever reviews it later. You
can always supply it later instead.

---

## For org admins

### What's mine to do?

Assigning roles, connecting repositories and clouds, and managing who's in the organization. Admin
rights gate *configuration* — they don't make you the reviewer for everything.

### Someone's away and work is stuck. What are my options?

You can act as a substitute approver, and for three roles — business stakeholder, product manager
and QA / test owner — you can turn on automatic cover for a single piece of work. Automatic cover is
recorded as *your* decision, because you authorised it. Use it to keep things moving, not as the
normal way of working.

### Which roles can't be covered automatically?

Architect, tech lead, domain expert, UX designer, SRE / ops and security / compliance. Those need a
named person, since the judgement they bring is the reason the decision point exists.

### How do I keep the queue healthy?

Check for **overdue** items weekly, make sure each role someone relies on actually has a person
assigned, and watch for one person accumulating every role — that's usually where a team's work
starts backing up.

---

## Going deeper

Setting up your code, cloud and plugin: [connect your code and your cloud](connect-your-repo-and-cloud.md).
Security, compliance, permission detail and audit logs: the
[Customer Onboarding & Security Guide](onboarding.md).
