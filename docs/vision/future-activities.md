# Future activities — product brain, constitution, and the feature cycle

Vision, 2026-09-04 (storage method and onboarding template the same day). **Not built. Not an ADR.
Not Mode A.**

Work goes **bottom to top**: one feature in one repo → that product (all its repos) → what agents may
learn.

**Already decided.** One org = one product (another product = another org, same name + suffix).
[spec-ontology.md](spec-ontology.md) is the *shape* of the brain. Other coding tools as a knowledge
source: **out of scope**. Constitution headings: later Mode A.

**Words.**

- **Brain** — live picture of what the product *is*.
- **Product constitution** — how agents *should work* on this product. One file set every repo of
  that product uses. Not a copy per repo. Not the brain.
- **Repo constitution** — this tree only: how to build and test it, what this service owns.
- **Feature cycle** — one feature from start to done in a repo.

---

## How we store it

Agreed 2026-09-04. Still vision — an ADR when we schedule the build.

Do **not** pick “knowledge graph *or* WikiSkill.” They are different jobs.

| Job | Store as | Rejected |
|---|---|---|
| **Brain** | Pages people can read and sign (arc42 sections) plus a **small map of typed links**: this section depends on that one; this feature touches that section; this code makes that section true. Update **only when a feature closes.** | WikiSkill as the brain. GraphRAG / a graph of every sentence. Rewriting the brain on every agent step. |
| **Product constitution + skills** | WikiSkill: digest (raw) → how-to wiki → gated skills. Agents **load the skills**, not the wiki. | A third pile. Merging each repo’s old `product-rules.md` upward. |
| **Code** | The code graph we already have. | Using it as the product’s story. |

Compile on close, not while the feature is open. The digest already exists — do not build a second log.

---

## What exists vs what we want

| Where | What | Today |
|---|---|---|
| **In the repo** | Feature dossier: open, people sign, close | **Have** |
| | Session log + digest at close (does **not** update the brain) | **Have** |
| | Agent runs kept; repo docs mirrored | **Have** |
| | Repo picture (baseline sections, file links, signatures going stale) | **Partial** — not filled in from a finished feature |
| | Two features on the same thing notice each other | **No** |
| | “Is another agent reading or writing this file?” | **No** |
| | A change in one cycle step shows up as work in the others | **Weak** |
| | Finished feature → PR, tests, release | **No** (parked) |
| **Repos → product** | Many repos, one product (one org) | **Decided** |
| | One brain, updated when a feature **finishes** | **No** |
| | One **product constitution** every repo operates | **No** — today a per-repo starter `product-rules.md` (often only in a throwaway clone) |
| | **Repo constitution** in git (`AGENTS.md`: this tree only) | **No** |
| | Brain and constitution kept as two things | **Wanted** (method above) |
| **Agents** | Learn in-repo while the feature is open (digest only) | **Partial** |
| | At close: digest → brain **and** constitution | **No** |
| | Agents learn from the constitution (WikiSkill), not the brain | **No** |
| | Every agent step writes the brain | **Must not** |

---

## A. In the repo — the feature cycle

**A1.** Keep the close digest. Do not write the brain until the feature is **done**.

**A2.** Before a change: is another agent **reading** this file, or **writing** it? Sign-off evidence
stays in the digest until close.

**A3.** While the feature is **open**, a change anywhere in its cycle is visible as work elsewhere.
Still no brain write until close.

**A4.** Feature → brain → code → tests (later: release). **Parked.**

---

## B. Repos → product

**B1.** Brain, product constitution, and repo constitution stay three things. Brain updates only at
close (A1).

**B2.** Product constitution = one shared file set (WikiSkill). Every repo **operates the same set**.
Repo constitution = this tree only, in **their git**. Do not merge N repo rules files to invent a
product constitution.

---

## C. Agents

**Open:** record what happened. Do not patch the brain.

**Closed:** send the digest up — refresh the brain (what is true) and the constitution (how to work
next time). Overrides land here.

---

## D. What connecting a repo should leave behind

Vision, 2026-09-04. **Not built. Not Mode A.** This is the template we want the *tool* to apply to
any new repo — derived from how we work here, **not** a copy of our `docs/` tree.

**Problem.** Connecting a repo today indexes the code and can paste a mixed “product rules” file
into a temporary clone (or keep it on the connection). It does **not** leave a short “how this
folder works” in their git, and it does **not** subscribe the repo to one shared “how this product
works.” Each repo gets its own picture. A second repo does not join the first. That is why later
agents guess, and why two services of the same product drift.

**Needed.**

| Leave this | Where | Meaning |
|---|---|---|
| Short **repo** file | **Their git** | What this service owns, folder layout, exact build/test commands, rules that are only true *here*, pointer to the hosted set. Working name: `AGENTS.md`. `README.md` stays for people. If they use Claude, `CLAUDE.md` can be one line pointing at `AGENTS.md`. |
| **Product how-to** | **Hosted, once per product** | Who must sign, Always/Ask/Never that apply everywhere, how a feature is opened and closed. Every repo of that product uses the same set. |
| **Product picture (brain)** | **Hosted, once per product** | Signed pages of what the product is. First repo: create a first draft. Later repos: add this service as a building block — do not start a second brain. |

Do **not** copy our constitution, specs, status, or vision into their repo. Do **not** keep the old
mixed `product-rules.md` as the lasting artifact. Do **not** invent the product how-to by merging
each repo’s file.

**First repo vs later repo.** Same git file. Hosted how-to and brain: create on the first repo,
reuse on the next.

**Already built vs not** (onboarding only):

| | Today |
|---|---|
| Connect, index, checklist, local or hosted clone | **Have** |
| Copy of their existing docs (mirror) | **Have** |
| Ask the org what the product is (one profile per org) | **Have** — useful, but it is an interview record, not the how-to and not the brain |
| First draft of 01/03/12 **per repo**, humans can sign | **Have** — still a per-repo snapshot, not one product brain |
| Open a feature, keep a digest | **Have** |
| Write `AGENTS.md` (or any repo constitution) **into their git** | **No** |
| One hosted how-to every repo uses | **No** |
| Second repo joins the same brain | **No** |
| Feature close updates brain + how-to | **No** |

Exact file names, commit vs PR, and who may write the git file: later Mode A.

---

## Not in this file

Lock grain. Constitution headings (Mode A). Other coding tools. A wiki above the product. File
occupancy (A2) is runtime, not a second docs pile.
