# Future activities — product brain, constitution, and the feature cycle

Vision, 2026-09-04 (constitution grain tightened the same day). **Not built. Not an ADR. No how-to.**

Work goes **bottom to top**: one feature in one repo → that product (all its repos) → what agents may
learn.

**Already decided.** One org = one product (another product = another org, same name + suffix).
[spec-ontology.md](spec-ontology.md) is only the *shape* of the product brain. Other coding tools as
a knowledge source: **out of scope**. File names and headings inside the constitution: later Mode A.

**Words.**

- **Brain** — live picture of what the product *is*.
- **Product constitution** — a **set of files** every repo of that product uses: how agents *should
  work* on this product. Plain docs, not a graph. Not a copy per repo.
- **Repo constitution** — only this tree: how to build and test it, what this service owns. Not
  product-wide rules.
- **Feature cycle** — one feature from start to done in a repo.

---

## What exists vs what we want

| Where | What | Today |
|---|---|---|
| **In the repo — one feature cycle** | A feature is a real record (dossier): open, people sign, close | **Have** |
| | A running log of that feature (session + digest at close) | **Have** — log does **not** update the brain |
| | Agents run on the code and we keep the run | **Have** |
| | Repo docs copied so we still have them after the clone is gone | **Have** (mirror) |
| | Picture of this repo (baseline sections, file links, signatures going stale if the text moves) | **Partial** — not filled in from a finished feature |
| | Two features touching the same thing notice each other | **No** |
| | “Is another agent already reading or writing this file?” | **No** |
| | A change in one step of the cycle shows up as work in the other steps | **Weak** — people notice; the system barely does |
| | Finished feature points at its PR, tests, release — not only files | **No** (parked) |
| **Repos → product** | Many repos, one product | **Decided** — they share one org |
| | One brain for the product, updated when a feature **finishes** | **No** — each repo has its own snapshot; close does not fold in |
| | One **product constitution** (a file set) every repo of that product operates | **No** — today only per-repo `product-rules.md`, mixing product and repo |
| | A **repo constitution** that is only this tree | **Wanted** — redefine; stop putting product rules here |
| | Brain and constitution kept as two things | **Wanted** |
| **Agents** | Learn inside the repo while the feature is open (digest, overrides, what moved) | **Partial** — digest exists; nothing trusted waits for close |
| | After close: digest goes **out** to the product brain and the product constitution | **No** |
| | Agents learn from the **product constitution** (WikiSkill = that file set, not a third pile, not the brain) | **No** |
| | Every agent step writes the brain while work is still in flight | **Must not** |

---

## A. In the repo — the feature cycle

### A1. Digest the cycle; do not write the brain yet

**Why.** Updating the product picture on every agent step is dangerous. Mid-feature work is half-done
and fights other work.

**Want.** Keep a digest of **everything** that happened on that feature (including human overrides
and docs that changed). The digest already exists at close — do not build a second log. The brain is
not written until the feature is **done**.

### A2. See other work on the same files

**Why.** Two features or two agents can edit the same file and never know.

**Want.** Before a change: is another agent/LLM **reading** this file, or **writing** it? Those are
two different questions. A sign-off’s evidence is not a write to the brain — it stays in the digest
until close (A1).

### A3. A change in one step is work in the others

**Why.** Intent, design, code, test, and release are linked. Today that link is weak.

**Want.** While the feature is **open**, a change anywhere in its cycle is visible as work elsewhere.
Still no write to the product brain until close.

### A4. Traceability — parked

**Why.** When a feature ships we have a PR, tests, sometimes a release. Today we only store “this
text talks about these files.”

**Want.** Feature → product picture → code → tests (later: release). **Parked.** No design here.

---

## B. Repos → product

### B1. Brain and constitution are two things

**Why.** “What the product is” and “how agents should work” are not the same document. Mixing them
lets a noisy run rewrite truth, or lets agents ignore the rules.

**Want.**

- **Brain** — live picture of the product. Updated only when a feature closes (A1).
- **Product constitution** — how agents should behave on this product (B2).
- **Repo constitution** — this tree only (B2).

Exact headings: later vision session, then Mode A.

### B2. Product constitution is one shared file set; repo constitution is this tree only

**Why.** Today each repo has its own `product-rules.md`, and product-wide rules sit in the same
place as “how to build this service.” Repos drift. Merging N repo files into a product constitution
would keep that drift.

**Want.**

- **Product constitution** — one **set of files** for the whole product. **Every repo** of that
  product **operates the same set** (reads it, proposes patches to it). Not a copy per repo. Not
  assembled from each repo’s old rules file.
- **Repo constitution** — **redefined**: only facts about *this* repository (build, test, what this
  service owns). Product-level rules do not live here.

WikiSkill is the **product constitution** file set. One thing agents learn from. Not a third pile.
Not the brain.

---

## C. Agents — first in the repo, then outside

**In the repo (feature still open).** Record what happened. Do not patch the product brain.

**Outside (feature closed).** Send the digest up: refresh the **brain** (what is true now) and the
**product constitution** (how to work next time). Overrides belong here, not as a live brain edit.

---

## Not in this file

How we store or lock any of this. Constitution headings (Mode A). Other coding tools. A wiki above
the product. File occupancy (A2) is a runtime concern when it is specified — not a second docs pile.
