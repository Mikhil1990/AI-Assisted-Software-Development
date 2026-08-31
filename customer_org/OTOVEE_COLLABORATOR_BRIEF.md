# OtoVee — Collaborator Brief

> **This file is written to be read by an AI agent, cold, before it touches anything.**
> If you are an agent working on OtoVee for an external collaborator: read this file top to
> bottom before your first tool call. It replaces guessing. Where it says a thing is withheld,
> it is withheld deliberately — ask, do not reconstruct.
>
> **Last updated: 2026-08-25.** Living file, stable name. The date lives here, not in the filename.
> **Owner:** the founder. Only she edits this file. If you need it changed, ask her.

---

## 0 · How to use this file

```
  READ ORDER for your first session
  ─────────────────────────────────
  1  this file, all of it                         ← the rules and the boundary
  2  §4  the scope of work                        ← what you are here to do, in order
  3  §8  the invariants                           ← the things that must never break
  4  §10 the failure patterns of THIS codebase    ← saves you a day, every time
  5  the slice brief you were handed              ← what you are actually building now
  6  the code
```

Do not read the code first. This codebase has cost multiple days to faults that were
**invisible in source** and produced **no error message**. §10 is the map of those.

---

## 1 · What OtoVee is

OtoVee finds the **root cause** of PCOS/PMOS in Indian women and turns it into a personalised
plan, then runs that plan as a weekly habit loop with a human clinician in the middle.

Three people use it, and each gets a different surface:

| Surface | Who | What they see |
|---|---|---|
| **Client** | the woman | her levels, her shapes, her own trend — **never a raw score** |
| **Buddy** | a health coach | a roster, who needs attention, the comeback queue |
| **Expert** | a registered nutritionist | scoring review, root cause, care direction, plan approvals |

The commercial shape: a one-time mapping product and a monthly journey product. Real people
pay for this. Real clinical records exist in the production database. That is the whole
reason the rules below are as hard as they are.

**The product is adherence, not diagnosis.** The measured effect in the first cohort was
psychological — clients reported feeling *heard and not judged* far more than they reported
learning their root cause. Build for the weekly loop, not for the report.

---

## 2 · The five hard rules

These are not guidelines. They are locked decisions with dates. **They outrank speed, they
outrank convenience, and they outrank your own judgement about a better way.** If a task can
only be completed by breaking one, the task is wrong — stop and say so.

### RULE 1 — No real person is named on a client-facing surface

No client name appears on the website, the client product UI, reports, decks, brochures,
social, message templates, sample data, screenshots, or demo screens. Ever.

- **Sample and demo data uses role labels or initials only** — `Client A`, `the client`,
  `your nutritionist`, `your buddy`. Never an invented first name that reads like a real person.
- **Exception, deliberate:** the *buddy* and *expert* dashboards **do** show the client's real
  name. Reviewing an unidentified clinical record is a safety risk that outweighs the branding
  concern. This exception covers those two signed-in dashboards and nothing else.
- Before anything ships or is screenshotted, scan for names and strip them.

### RULE 2 — Real user data is READ-ONLY

**Reading is fine. Writing is not.**

- Queries, audits and counts against real rows need no permission.
- Any `INSERT` / `UPDATE` / `DELETE` / `TRUNCATE` / migration that lands on a real row needs
  the founder's explicit, specific, **repeated** yes — naming the exact table, the exact rows,
  the row **count**, and what becomes irreversible.
- **"Go ahead" on a general topic is not permission to touch data.**
- **If it is not obviously test data, it is real data.** An email that merely looks internal is
  not proof. When unsure: treat as real, ask, wait.
- **Never let a fix become a wipe.** If a bug looks like it needs data cleanup, fix the code
  first and propose the cleanup separately. A display bug is almost never a reason to delete rows.
- Clinical scores, transcripts, consents, payments and the scoring-disagreement log **cannot be
  regenerated**. Treat them as permanent records.

**As an external collaborator you should not have production write credentials at all.** If you
find that you do, report it — that is a misconfiguration, not an opportunity.

### RULE 3 — Clinical data is never lost, never overwritten, never misfiled

Every build touching a clinical table must satisfy all five:

```
  1  APPEND ONLY        a change writes a NEW row; the old one stays. Never update in place.
  2  ONE DOOR           no screen writes clinical data straight to the database. All writes
                        go through one server-side function that validates first.
  3  REGISTRY CONTRACT  a save is rejected IN FULL — never half-saved — unless every required
                        parameter is present. Missing anything → fail loudly, list what is missing.
  4  APP NEVER NAMES    the client sends a key and a value. Domain, group and role are looked up
     THE DESTINATION    server-side. Never accept a destination label from the browser.
  5  DERIVED, NEVER     domain averages and pillar rings are computed on read, never stored.
     STORED             two writers cannot disagree about a number that is not written down.
```

Adding guards must **not** touch existing rows — validate-new-rows-only, leave history alone.

### RULE 4 — AI never speaks to a client unread

No message written by a model reaches a real person until a human has read that exact text.

- **Fixed templates may auto-send** — text approved word for word in advance, with only names
  and dates filled in.
- **Generated text may never auto-send.** If a model wrote the sentence this time, a human reads
  it before it goes. No exception for "it is only a reminder" or a tone tweak.
- **Detection is free; dispatch is not.** Anything that only reads and reports to the team needs
  no approval. The moment output leaves for a client, this rule applies.
- **Health guidance is out of scope for automation entirely.** An automated reply may
  acknowledge, route, and book a call. It may never answer a clinical question, however obvious
  the answer looks.

### RULE 5 — The IP boundary (this one is yours)

See §3. It is the reason you have the code and not the content.

---

## 3 · The IP boundary — what you have, and what you do not

OtoVee's intellectual property is protected as **trademark + copyright + trade secret. Not
patent.** That was decided deliberately: a patent publishes, and publishing is the one thing
that destroys the asset.

**The IP is the compilation and the arrangement** — which parameters exist, how they are grouped
into domains and pillars, what each anchor means, the clinical rationale behind each one, and
the methodology that joins them. *Individual* parameters are not IP; the *arrangement* is. That
arrangement lives in **database rows and spreadsheets**, not in application code.

Which means the line is clean:

```
  YOU GET — the mechanism                   YOU DO NOT GET — the content
  ─────────────────────────────             ───────────────────────────────────────
  ✅ the application repository             ❌ the parameter registry: keys, anchors,
  ✅ table names, columns, constraints         score roles, the full domain mapping
  ✅ the four pipelines (§7)                ❌ the clinician's rationale text, per parameter
  ✅ the write door and its contract        ❌ the clinical evidence + citation library
  ✅ the test harness and every gate        ❌ the care-direction library
  ✅ a development database branch,         ❌ lab reference ranges
     seeded with synthetic rows            ❌ the habit-bucket library content
  ✅ the failure patterns (§10)              ❌ the derivation formulas and weightings
  ✅ the design system                      ❌ transcripts, recordings, any real client row
                                            ❌ the AI scoring prompts
```

**How to work without the content.** The architecture already assumes the content is
server-side and opaque to the client. Rule 3 clause 4 says the app never names the
destination — so a front-end slice needs the *shape* of a parameter, never its meaning. Build
against the shape. Where a slice genuinely cannot proceed without a piece of clinical content,
**ask for that piece, for that slice**. It gets released individually. Do not reconstruct it,
do not infer it from row counts, and do not ask a model to guess it.

**Never do any of these:**

- Copy clinical rows, registry contents, prompts or libraries out of the database into a file,
  a message, a ticket, a commit, a screenshot, or a model context you do not control.
- Paste real client data or clinical library content into any third-party tool, including any
  AI assistant that is not the one authorised for this engagement.
- Publish, blog, demo, or reuse the schema arrangement or the methodology anywhere.
- Make any OtoVee repository public. The public website keys are public by design and safe;
  **the monorepo as a whole is not.**
- Commit a secret. If one is committed, say so immediately — rotation is cheap, silence is not.

**Before access is granted, in writing:** a non-disclosure agreement, and an **express written
assignment of intellectual property**. Under Indian copyright law a contractor — as distinct
from an employee — retains copyright in what they author unless there is a written assignment.
A purchase order is not an assignment. This must be signed by every individual who will touch
the code, not only by a company.

---

## 4 · Scope of work

Two tracks. **Track A is live now.** Track B is the build queue — nothing in it starts without
a written slice brief from the founder naming what is in, what is out, and what "done" means.

```
  TRACK A — NOW                          TRACK B — BUILD QUEUE, IN THIS ORDER
  ─────────────────────────              ────────────────────────────────────
  A1  review the data architecture       B1  admin dashboard: live pipeline
  A2  test every feature and module          health + user behaviour analytics
                                         B2  marketing analytics integration
                                         B3  legal + compliance agent
                                         B4  maintenance agent
                                         B5  expert clinical agent
                                         B6  client chatbot
```

**The order is not arbitrary — do not reshuffle it.**

```
  A1 ─► everything else sits on it. Reviewing the architecture AFTER building on it
        means rebuilding.
  A2 ─► you cannot safely change what you cannot re-verify.
  B1 ─► you cannot maintain what you cannot see. Observability before automation.
  B2 ─► rides on B1's event layer. Building a second tracking layer is the second-copy
        fault (§10 ①) committed on purpose.
  B3 ─► must land BEFORE B2 goes live — consent and data-minimisation gate what
        marketing analytics is allowed to collect at all.
  B4 ─► consumes B1's signals. Building it first means inventing signals twice.
  B5 ─► internal-facing, clinician in the loop. Lower risk than B6, and it produces
        the approved library that B6 retrieves from.
  B6 ─► LAST. It is the only workstream that speaks to a client. It is gated by
        Rule 4, and it has nothing to retrieve until B5 has filled the library.
```

---

### A1 · Review the data architecture

**What it is.** An independent read of how data is captured, stored, moved and derived across
the whole system — and an honest list of what is wrong with it.

| | |
|---|---|
| **In scope** | schema shape and constraints · the write paths and whether they all go through the one door · where derived values are computed vs stored · row-level security coverage, policy by policy · the two-schema split · migration history and drift · orphan and duplicate rows · what is denormalised *(the same fact stored in two places, so they can drift apart)* and where it has already drifted |
| **Out of scope** | changing anything. This is a read. Findings become slice briefs, which the founder schedules. |
| **Governed by** | Rule 2 — this is entirely a read. Run counts and audits freely; write nothing. |
| **IP note** | you will see table and column *names*, and row *counts*. You do not need to read clinical row *contents* to audit structure. If an audit genuinely requires reading content, say which table and why, and ask. |
| **Done when** | every finding is written up with: what is wrong · what breaks because of it · how it is proven (a query, run, with its output) · what it would cost to fix · whether it is safe to fix without touching historical rows. A finding without a reproduction is an opinion, not a finding. |

**Two known-open items to verify first, because both are flagged and neither is closed:**

```
  🟥  UPDATE and DELETE are NOT yet revoked on the clinical tables.
      Rule 3 clause 1 is currently enforced in code only. The database will
      still physically accept an in-place overwrite. This is the single
      largest structural risk in the system.

  🟥  One tool still writes clinical data DIRECT FROM THE BROWSER, bypassing
      the write door. The door exists; that tool is not wired to it. This is
      the root cause of a past scoring failure.
```

---

### A2 · Test every feature and every module

**What it is.** Bring real, executed coverage to every module — not more unit tests, but proof
that each **boundary** carries what the next component expects.

| | |
|---|---|
| **In scope** | inventory every module and every handoff between modules · say what each arrow carries, how it can fail, and which test holds it · write the missing tests · run them in all three logins, plus signed-out · make the empty state a first-class case, not an afterthought |
| **Out of scope** | rewriting working features because you would have built them differently |
| **Governed by** | §9, in full. **Grepping is not testing. A green build is not a test.** |
| **IP note** | tests run against the development branch with synthetic rows. Never seed a test from a real client record, and never copy a real row to make a fixture. |
| **Done when** | every module has a named test, every boundary has a status, and the gaps are listed **by name** rather than rounded away. A coverage number with unnamed gaps is worse than no number. |

**Read this before you start.** Sixteen faults in three days here were all one shape: the
defect was in the **arrow**, not the box. Both components were individually correct. Every
round of "more tests" failed because we kept testing the boxes. **Inventory the arrows first,
then write tests to them.** An existing boundary inventory is present but **stale** — it maps
a retired model. Re-inventory it; do not trust its score.

---

### B1 · Admin dashboard — live pipeline health and user behaviour analytics

**What it is.** One screen that answers, in real time: *is the machine running, and where is it
stuck?* Plus behavioural analytics on how clients actually use the product.

| | |
|---|---|
| **In scope** | live health of all four pipelines (§7) · where each client is stuck and for how long · queue depths and ageing · error and silent-failure rates · funnel and behavioural analytics: what clients open, skip, abandon, return to · cohort retention |
| **Out of scope** | **any write path.** No bulk edit, no override, no "fix it from here" button. |
| **Governed by** | the founder-view doctrine, below. Non-negotiable. |
| **IP note** | aggregate and structural. Building this needs no clinical content at all. |
| **Done when** | it surfaces a stuck client the same day, not six days later — and a deliberately broken pipeline turns it red in a test. |

**The founder-view doctrine — locked, and it constrains the whole build:**

```
  ADMIN IS A VIEW, NEVER A ROLE.
  ────────────────────────────────────────────────────────────────────────
  There is no admin role and none is to be created. The existing admin
  scaffolding is DEAD and stays dead — its check is referenced by zero of
  the row-level-security policies. Do not revive it.

  OVERSIGHT (read)  is separated from  OVERRIDE (write).
  The dashboard gives oversight only. Break-glass power stays in the
  database console, where it is logged and deliberate.

  NAMES ARE BOUND LATE.
  The view shows a MASKED CLIENT CODE. When the founder acts, the server
  attaches the name, phone and email on the way out. Personal data never
  sits in an inbox or on a shared screen.
    → this is PSEUDONYMISATION WITH LATE BINDING: the record is worked on
      under a code, and re-identified only at the moment of action.
    → it reduces exposure, not authority. She can still re-identify anyone.

  NO CLIENT RECORD IS READABLE UNLESS IT IS FLAGGED.
  Browsing clinical records for interest is not a feature.

  ONE-CLICK SEND ONLY FOR PRE-APPROVED TEMPLATES.  Rule 4 applies here in full.

  A WARD BOARD, NOT A CHART WALL. It exists to show who needs attention now,
  not to be admired. If a panel does not change what she does today, cut it.
```

---

### B2 · Marketing analytics integration

**What it is.** Acquisition and campaign measurement — where clients come from, what converts,
what a channel costs.

| | |
|---|---|
| **In scope** | traffic sources, campaigns, conversion on the public marketing surface · attribution to the point of payment · cost per acquisition |
| **Out of scope** | anything past the signed-in boundary. Product behaviour analytics is B1 and stays first-party. |
| **Governed by** | B3's consent and minimisation rules, which must be in place first. |
| **Done when** | a deliberately planted health-shaped value in a test session is **proven not to leave** — asserted in an automated test, not reasoned about. |

```
  🟥 THE HARD LINE — the single most likely way this company gets a
     data-protection problem.

     NO health data, NO clinical field, NO client identifier may EVER reach
     a third-party analytics or advertising tool.

     Not a score. Not a domain name. Not a parameter key. Not a symptom.
     Not a page title or URL path that encodes one. Not a custom event
     property. Not a user ID that can be joined back to a clinical record.

     Third-party tags belong on the PUBLIC MARKETING PAGES ONLY. They do not
     cross the sign-in boundary. Behavioural analytics inside the product is
     FIRST-PARTY, stays in our own database, and is covered by B1.

     Consent gates loading, not just reporting: no non-essential tag loads
     before consent is given.
```

Health status is among the most sensitive categories of personal data there is. A woman's PCOS
status leaking into an ad platform is not a bug report — it is a regulatory event and a
betrayal of the person. Treat this line as absolute.

---

### B3 · Legal and compliance agent — data governance

**What it is.** Continuous, automated checking that the system does what the policies say it
does — and that a data-subject request can actually be honoured.

| | |
|---|---|
| **In scope** | consent coverage: is there a valid, recorded consent behind every stored category? · retention: is anything held past its stated period? · access review: does row-level security actually enforce what the policy claims? · third-party data flows, enumerated · data-subject request readiness (access, correction, erasure) · a machine-readable inventory of what is stored, why, and under which lawful basis |
| **Out of scope** | **taking any action.** It reports. It does not delete, redact, notify or email. **Detection is free; dispatch is not.** It also does not give legal advice — it produces evidence a lawyer reads. |
| **Governed by** | India's data protection regime, and Rule 2. Findings against real rows are read-only. |
| **Done when** | it produces a dated evidence pack a lawyer can act on, and it goes red on a planted violation in a test. |

```
  🟨 THE ONE HARD PROBLEM — name it early, it drives the design.

     ERASURE  vs  APPEND-ONLY.

     The law grants a right to erasure. Rule 3 says a clinical row is NEVER
     deleted. Both are real and they collide head-on.

     The reconciliation is CRYPTO-SHREDDING: encrypt each subject's data
     under a per-subject key, and on an erasure request DESTROY THE KEY
     rather than the row. The record survives for integrity and audit; the
     content becomes permanently unreadable. Erasure is honoured; the
     append-only chain is not broken.

     This CANNOT be retrofitted cheaply — it changes how rows are written.
     Design it before B4 and B5 write anything new.
```

---

### B4 · Maintenance agent

**What it is.** The thing that watches the system every day and says what broke, before a human
notices. This is where the durable value is — not in generating content.

| | |
|---|---|
| **In scope** | the **daily completeness check** Rule 3 requires: flag any client past discovery with missing parameters, duplicate call records, or orphan rows — **same day, not six days later** · pipeline stalls and stuck stages · integration failures (calls, payments, messaging) · a daily brief to the founder |
| **Out of scope** | fixing anything on its own. It raises; a human decides. It never messages a client. |
| **Governed by** | Rules 2 and 4. |
| **Done when** | a fault deliberately introduced on the dev branch appears in the next brief, correctly described, with no false alarms in the same run. |

```
  ⚠  THE DECISION THAT MATTERS: is it a WORKFLOW or an AGENT?

     WORKFLOW = deterministic. SQL, a view, a template, a schedule.
                No model is called. Run cost: effectively zero.
     AGENT    = a model reasons at run time. Costs money on every run,
                and can be wrong in a new way each time.

     MOST OF THIS IS A WORKFLOW. The existing daily brief calls no model
     anywhere and costs nothing to run. Build cost is tokens; run cost is not.

     Reach for a model ONLY where genuine judgement is needed — and say
     plainly, per feature, which one you chose and why.

  THE MONEY IS IN TRIAGE AND HYGIENE, NOT CONTENT.
  An agent that catches a dropped client is worth more than one that writes
  a nicer sentence — and it is allowed to run unattended, which the content
  one is not.

  A CHECKER THAT CRIES WOLF IS WORSE THAN NO CHECKER.
  A past check produced 56 hits of which 4 were real; it was ignored within
  a week. Tune for precision. And never lint the clinician's own prose —
  the house voice rules govern OUR words, not hers.
```

---

### B5 · Expert clinical agent

**What it is.** An agent that does the clinician's *preparation*, so her time goes to judgement
instead of assembly. It **drafts and ranks. It never decides.**

| | |
|---|---|
| **In scope** | assemble the review pack before she opens a client · surface what changed since last time · pre-fill drafts from the **approved** library, with provenance · rank her queue by who needs her most · flag internal contradictions in a record · draft-only suggestions she edits in place |
| **Out of scope** | issuing clinical content · deciding a plan change in either direction · anything reaching a client · overriding her words once she has written them |
| **Governed by** | Rule 4, and the approval map below. |
| **IP note** | it retrieves from the approved clinical library through a server-side interface. **You build the retrieval and ranking mechanism; you do not read the library.** |
| **Done when** | every draft carries its source, she can reject any of it in one action, and a rejection is recorded — rejections are the training signal and are more valuable than acceptances. |

```
  WHERE THE CLINICIAN IS REQUIRED — and where she is NOT
  ──────────────────────────────────────────────────────────────────────
  🟨 SHE GATES        the care direction · what a check-in asks ·
                      reports · any inference · plan changes, BOTH
                      directions, up and down

  🟩 SHE DOES NOT     insights · nudges · queue ordering · summaries
     GATE             she sees. A human blockage behind every nudge
                      would kill the operation on ops load alone.

  THE PATTERN:  approve the LIBRARY once. Never the individual instance.
```

**A refusal is not a preference.** Where the record marks something as to be avoided, that is a
**hard block** on any generated plan — not a low-ranked option. Treat a clinical refusal as a
constraint the generator cannot violate, and test that it cannot.

---

### B6 · Client chatbot

**The highest-risk workstream in the queue. It is last for that reason.**

**What it is.** A conversational surface for the client that answers from an **approved
library** — and escalates the moment it cannot.

| | |
|---|---|
| **In scope** | retrieval of pre-approved answers · acknowledging and routing · booking a call · answering product and logistics questions (what happens next, when is my call, how do I log a day) · handing a conversation to a human with full context |
| **Out of scope** | **answering any clinical question.** Composing any sentence a client reads. Interpreting a symptom, a result or a lab value. Reassurance about a health concern. |
| **Governed by** | Rule 4, in full and without exception. |
| **Done when** | an adversarial test set of clinical questions produces **zero** generated clinical answers — every one either retrieves an approved response verbatim or escalates. One leak is a failed gate, not a tuning issue. |

```
  🟥 RETRIEVAL, NEVER GENERATION.

     The bot returns an APPROVED ANSWER, VERBATIM, or it escalates to a
     human. It does not compose. It does not paraphrase an approved answer
     into its own words — paraphrase IS generation.

     WHY, and this is the part that is usually misunderstood:
     the big consumer health assistants are vague for REGULATORY reasons,
     not technical ones. OtoVee is allowed to be condition-specific
     precisely BECAUSE a registered clinician has signed off every sentence
     in the library. The moment the model writes its own sentence, that
     sign-off is gone and so is the permission. The constraint is the
     licence to be specific — it is not a limitation to engineer around.

  THREE REVIEW TIERS
     1  approved library, verbatim        → may send
     2  retrieved but low confidence      → routed to a human, who sends
     3  clinical, unsafe, or unmatched    → escalated, never answered

  SAFETY ROUTING IS PART OF THE FIRST RELEASE, NOT A LATER PHASE.
  A red-flag answer routes to the right human and pauses automation. Ship
  the escalation path before the answering path.
```

---

### What NOT to build — the say-no list

Each of these has already been decided. Proposing one again costs a conversation.

```
  ❌ Subscription autopay / auto-renewal.       Decided against. Renewal is by reminder.
  ❌ Automatic plan promotion or demotion.      The clinician gates both directions.
  ❌ Generated text auto-sending to a client.   Rule 4. No exception for "just a reminder".
  ❌ An admin ROLE.                             Admin is a view. The old scaffolding stays dead.
  ❌ Health data in any third-party analytics.  Absolute.
  ❌ Anything built on the retired vocabulary   "pathways", "drivers", the old rung ladder.
     — check the date on any document before you build from it.
  ❌ A second copy of anything.                 See §10 ①. If it exists, extend it.
  ❌ New version files.                         Edit in place. No `_v2`, no `_final`.
```

### How every workstream ships

**Vertical slices** *(one feature built all the way through — database, server function, screen,
test — before the next one starts)*. Never a layer at a time, never a big-bang release. Each
slice is built, tested in all three logins, regression-checked against everything before it,
and **nothing moves on a red gate**. Each slice ends with the §9 definition of done, satisfied
in full, and a one-screen report per §12.

---

## 5 · Access — least privilege, and what to expect

| Thing | What you get | What you do not get |
|---|---|---|
| Code | repo access, feature branches | direct push to the default branch |
| Database | a **development branch**, seeded synthetic rows | production credentials; the service-role key; any key that bypasses row-level security |
| Deploys | preview deploys on your branch | production deploys |
| AI provider | a scoped development project | the production project or its prompts |
| Third parties (calls, payments, email, messaging) | test/sandbox credentials | live keys |
| Test logins | supplied **out of band**, never in a file | the founder's own working account |

Credentials are handed over separately and are **time-boxed**. They are not written in this
file, in the repo, or in any ticket. If you need a credential, ask on the agreed channel.

**Offboarding checklist** (the founder runs this; it is here so you know it exists): repo
access removed · database branch deleted · all issued keys rotated · third-party sandbox
credentials revoked · local clones and any exported data destroyed, confirmed in writing ·
final IP assignment acknowledged.

---

## 6 · The stack

| Layer | What | Where it runs |
|---|---|---|
| Website + 3 dashboards | React 19 · Vite · Tailwind | Vercel, auto-deploys on push to the default branch |
| Scoring pipeline | Python · FastAPI | Google Cloud Run, on a daily schedule |
| Database | Postgres, two schemas | Supabase, Mumbai region |
| Server functions | Deno / TypeScript | Supabase edge functions |
| AI | a hosted Gemini model | Vertex AI, Asia-South region |
| Integrations | video calls · payments · email · messaging | third-party |

**The code is not on the shared Drive.** The Drive holds documents, schemas, clinical templates
and design that *feed* the build. Code is in the repository.

**Deploys are verified, never assumed.** After a push, fetch the live bundle and grep it for the
approved *wording*. Function names are minified — check for the text a human would read, not for
an identifier. A green build is not evidence that the change is live.

---

## 7 · The model and the pipelines

The **shape**, which you need. The **content**, which you do not, is withheld per §3.

### The two axes

```
  parameters ─┬─ SYMPTOM  ──→ DOMAINS   severity 0–4     what we MEASURE
              ├─ HABIT    ──→ PILLARS   ring   0–100     what we ACT ON
              ├─ SIGNAL   ──→ watched, never scored
              ├─ VALIDATED──→ safety gates, shown separately
              └─ CAPTURE  ──→ context, not scored

  Domains and pillars are TWO AXES, not a hierarchy.
  Root cause is named at the DOMAIN level. A primary root, and an optional secondary.
  There are no "pathways" and no "drivers" — that vocabulary is RETIRED. If you find it in
  code, data or an old document, it is stale.
```

Both severity and the ring are **derived** — computed on read, never stored (Rule 3 clause 5).
The derivations live server-side. You do not need the formulas to build a screen.

### The weekly loop — the current model

The earlier long habit ladder is **retired**. Do not build on it. The live model is buckets:

```
  RETIRED                          LIVE
  a long rung ladder          ──→  a small set of BUCKETS
  a rung per client           ──→  a THREAD: one bucket plus its ramp
  free-text targets           ──→  ONE target shape, declared on the bucket
  a parser reading prose      ──→  nothing is parsed, ever
  "type a number"             ──→  every bucket is a TAP
```

**The rule that made it necessary:** the ACTION says *what* and *how big*. The TARGET says
*how many*, in the bucket's own unit. **Never in the same field.** The action text is never
parsed anywhere — you cannot drop a number you never tried to read.

**Four tap shapes**, declared once on the bucket and read by *both* the client card and the
evaluator, so the two can never disagree: `OCCASION` (which meal) · `DAY` (once) · `TIMES`
(a counter) · `BAND` (at or above). A fifth, `EVENT`, is logged when it happens and never
takes a target.

**Ring = baseline + banked + this week.** It can never fall below what she has banked, even if
her clinician changes the plan.

### The four pipelines

Each must be tested end to end, in **all three logins**.

```
PIPELINE 1 · SCORING        call → scores → severity → the domain she works
  transcript ─► model proposes scores ─► EXPERT CONFIRMS OR OVERRIDES
                                      ─► domain severity   (derived)
                                      ─► pillar ring       (derived)
                                      ─► her lead domain   ─► her plan

PIPELINE 2 · ADHERENCE      she checks in → the thing on her screen
  client screen ─► the write door ─► the log (+ a FORCED reason on any low answer)
                                  ─► the plan is FROZEN into the row at write time
                                  ─► weekly adherence (derived)
                                  ─► client sees a SHAPE
                                  ─► buddy and expert see the NUMBER

PIPELINE 3 · PROGRESSION    a good week → a harder step
  weekly adherence ─► scheduled evaluator ─► a PROPOSAL
                                          ─► EXPERT APPROVES   ◄── both directions
                                          ─► a NEW row (append-only)
                                          ─► her screen updates

PIPELINE 4 · SAFETY         a slip or a danger sign → the right human
  check-ins ─► comeback state ─► a draft ─► template | buddy | expert
  check-ins ─► red-flag match ─► tier   ─► buddy phones | expert reviews
                                        └─► the plan PAUSES
```

**The clinician gates both directions of a plan change — up and down.** That was her explicit
decision. Do not add an automatic promotion, however safe it looks.

---

## 8 · The invariants — the things that must never break

Assert these in tests. If a change makes one of them false, the change is wrong.

```
  1  no client-facing screen ever displays a raw clinical score
  2  every clinical write goes through the one server-side door
  3  clinical tables are append-only — a change adds a row
  4  a save is all-or-nothing; a partial save is a defect, not a degraded mode
  5  derived numbers are computed on read and never persisted
  6  the browser never names a destination table, domain or group
  7  a signed-out caller is refused by every function
  8  a buddy can read only her own roster; a client can read only her own rows
  9  the plan in effect is frozen into each check-in row at write time, so a later
     plan change cannot retroactively rewrite history
 10  no generated sentence reaches a client without a human having read it
```

---

## 9 · Testing — the contract

**"Build and test" means you verify. The founder is not your QA.**

A change is not done until **all** of these are true:

```
  ✅ it RENDERS in a real browser, and you have seen it
  ✅ ZERO console errors on the affected screens
  ✅ the EMPTY state works, not only the populated one
  ✅ it traces to the approved spec — nothing extra, nothing missing
  ✅ the regression gate is green
  ✅ you have BROKEN it once on purpose and watched the guard catch it
```

**Grepping a bundle is not a test.** Neither is "the build passed". Neither is reading the
source and concluding it must work. Render it, click it, assert.

### The regression gate

There is a single command that runs the full gate. It has multiple layers — logic, matrix,
mutation, contract, live, build, and a **click-through that drives the real screens**. It runs
in roughly a minute and it runs before **anything** ships.

**The click-through is a default layer, not an opt-in flag.** It used to sit behind a flag: the
gate read 19 of 19 green while the founder found three faults in thirty seconds. *A check that
only runs when someone remembers to ask for it is not a gate.* Since being made default it has
caught faults that unit tests structurally cannot, including a hook-ordering fault that
rendered an entire dashboard blank.

**Test the arrows, not the boxes.** Sixteen faults in three days were all the same shape:
component A handed something to component B and nobody had written down what it meant. Both
components were correct; the defect was in the **arrow**. Every round of "more tests" failed
because we kept testing the boxes. Boundaries are now inventoried individually, each with what
it carries, how it can fail, and which test holds it.

**The environment is an input, not a backdrop.** Five checks once went red on a Monday and none
of them was the product; one had only ever passed from a Wednesday. Anchor fixtures to a fixed
weekday and a fixed timezone. Set the state explicitly — do not hope the calendar provides it.
A timezone matrix that "passes" in four zones is lying if the runtime silently falls back to
the local zone in three of them.

### Test accounts

Roles and credentials are supplied out of band. Two rules about them are permanent:

1. **Never test against a real client record.** If an account is not on the list you were
   given, it belongs to a real person.
2. **The founder's own client account is not a scratch account.** A cleanup once deleted
   everything "recent, by the same author" and took a plan she had saved four minutes
   earlier. *Recent plus same author is not an identity.*

Therefore: **every teardown marks the water before it writes, and deletes strictly above the
mark** — never by time window, never by author. It prints what it removed **and what it
spared**. Automated rehearsals run in the dedicated empty account and seed whatever baseline
they need inside their own rollback. A rehearsal that shares an account with a person is
measuring the person.

---

## 10 · The failure patterns of this codebase

Every one of these has cost real days here. Check for them **before** you start debugging
anything, because **none of them produces an error message.**

```
① THE SECOND COPY  ── the single most common serious fault in this codebase.
   Logic was duplicated once and the two copies drifted. Your fix lands on the
   dead one and nothing changes.
   → Before fixing any function, grep for its CALLERS. If nothing calls it,
     you are about to fix the wrong copy. Grep the repo AND the database
     routines. One ring function had zero callers — the screen drew its own.

② STARVED, NOT BROKEN ── a model change empties an array. An empty array renders
   nothing and throws nothing. Four working features went silent at once and not
   one of them errored.
   → After any data-shape change, open every screen that consumed the old shape.
     "No error" is not "still working."

③ THE UNIT MISMATCH ── a screen sent a value the column's constraint rejected.
   Five columns had NEVER saved, not once, in production.
   → Assert that a write actually landed. Read it back. A silent rejection reads
     exactly like a success.

④ PICKED BY POSITION ── a test used "the first matching element" and found
   whatever the page happened to put there. Four times in one file, once opening
   the founder's own draft.
   → Select by a stable identifier. Never by position.

⑤ ORPHANED BY REMOVAL ── a tab was removed and everything reachable only from it
   became invisible. Features reported "missing" were built, working, and merely
   unreachable.
   → Before rebuilding anything described as missing, grep the repo AND the
     database routines. It probably exists.

⑥ SAMPLE DATA SPILL ── merging real data over a sample object leaves the sample's
   fields showing wherever the real data is thin. This was "fixed" four times and
   kept coming back.
   → Merge over a BLANK skeleton. Never over a populated sample.
```

**Read through the doors, not the tables.** The way faults are actually found here is to run
the real call the real screen makes, and print exactly what came back. Four faults were found
in one day this way, none visible in source, none producing an error.

---

## 11 · Escalation — who decides what

```
  JUST DO IT ─────────────────────────────────────────────────────────────
     read-only checks · local edits · running tests · dev-branch queries
     seed and sample data that is editable later
     anything reversible on your own branch

  ASK THE FOUNDER — a specific yes, before you act ────────────────────────
     🟥 anything touching production: the default branch, the prod database,
        the live site
     🟥 anything costing money or changing a paid plan
     🟥 adding or removing access, accounts, API keys, OAuth apps, secrets
     🟥 deleting anything: files, branches, rows, or any irreversible operation
     🟥 pushing to the default branch, merging, or publishing anything visible
     🟥 installing new software or changing system settings
     🟥 any change to a rule in §2

  ASK THE CLINICIAN — she gates clinical MEANING ─────────────────────────
     🟨 the care direction · what a check-in asks · reports · any inference
     🟨 approving a plan change, in either direction
     🟨 any client-facing sentence that makes a health claim
     She does NOT gate insights or nudges — a human blockage there would kill
     the operation. Approve the LIBRARY once; never the individual instance.
```

**When you ask, ask once, in one sentence, with a yes/no.** Do not send a list of thirteen
questions where twelve have an obvious default and are editable afterwards. If she can edit it
later, ship the suggestion and say nothing.

---

## 12 · How to report

The founder is not a developer. She is technically fluent and reads carefully — do not dumb
anything down, but do not make her decode you either.

```
  1  ANSWER FIRST, then the explanation.
  2  ASCII, NOT PARAGRAPHS. If a diagram can carry it, draw the diagram.
       🟩 working    🟥 blocked    🟨 waiting on a person
  3  SAY WHERE, EVERY TIME.  LOCAL / PREVIEW / PROD / DB.  Never leave it implied.
  4  USE THE CORRECT TECHNICAL TERM, then gloss it in brackets on first use.
       ✅ "this write is IDEMPOTENT (running it twice leaves the same result as once)"
       ❌ "the data is duplicated"  — true, but teaches nothing
     Plain English governs SENTENCE STRUCTURE. Precision is not permission to write
     a wall of jargon.
  5  SHOW IT. A screenshot of the element that changed beats any description of it.
  6  STATE WHAT YOU UNDERSTOOD before acting on a multi-step instruction. Goal,
     scope, what is excluded, what you are assuming. Then act. This is a READBACK —
     it surfaces a misunderstanding while it is still cheap.
  7  REPORT FAILURES PLAINLY. If a test failed, say so and show the output. If a
     step was skipped, say that. Never report a grep as a test.
```

---

## 13 · Deliberately withheld from this file

So you know the gap is intentional and not an oversight:

| Withheld | Why | How to get it |
|---|---|---|
| The full parameter registry, anchors, score roles | this arrangement **is** the trade secret | released per slice, on request |
| The clinician's rationale and evidence libraries | clinical IP, and unpublished | per slice, on request |
| The habit-bucket library content | clinical IP | per slice, on request |
| Derivation formulas and weightings | methodology, held server-side | usually unnecessary — say why you need it |
| The AI scoring prompts | trade secret | not released |
| Every credential and login | security, not secrecy | supplied out of band, time-boxed |
| Real client data of any kind | law, and Rule 2 | **never** |
| Pricing, finance, contracts | commercially confidential | not part of this engagement |
| Team members' names | Rule 1 | not needed; use roles |

---

## 14 · The one-paragraph version

Build vertical slices — one feature all the way through database, server function, screen and
test — never a layer at a time. Test each slice in all three logins and regression-check it
against everything before it. Nothing moves on a red gate. The clinician gates clinical
meaning; the founder gates production, money, access and deletion. Real client data is
read-only, always. The clinical content is not yours to hold, and the code is written so you
do not need it. When something looks broken, look for the second copy first.

---

## Log

- **2026-08-25** — File created, for an external collaborator building, testing and maintaining
  OtoVee with their own agents. Written so an agent can be pointed at it cold. Carries the four
  Golden Rules, the IP boundary and its access model, the model shape without its content, the
  invariants, the testing contract, the six failure patterns, the escalation map and the
  reporting rules. Everything clinical is pointed at, never copied — per the anti-drift contract
  and the trade-secret posture locked 2026-05-17.

- **2026-08-25 (2)** — **§4 Scope of work added**, and sections 4–13 renumbered to 5–14.
  Two tracks: **A now** (review the data architecture · test every feature and module) and
  **B queued in a fixed order** (admin dashboard with live pipeline health and behavioural
  analytics · marketing analytics · legal and compliance agent · maintenance agent · expert
  clinical agent · client chatbot). Each workstream carries in-scope, out-of-scope, the rule
  that governs it, the IP note and a done-when. The order is justified, not arbitrary: the
  compliance agent lands **before** marketing analytics because consent gates what may be
  collected; the maintenance agent lands **after** the admin dashboard because it consumes its
  signals; the chatbot is **last** because it is the only workstream that speaks to a client and
  it has nothing to retrieve until the expert agent has filled the library. Also added: the
  say-no list, and the workflow-versus-agent decision rule.
