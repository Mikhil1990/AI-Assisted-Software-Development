# Future activities — product brain, constitution, and the feature cycle

Vision, 2026-09-04 (storage method and onboarding template the same day; product-map diagrams
and heading draft 2026-09-05). **Not built. Not an ADR. Not Mode A.**

Work goes **bottom to top**: one feature in one repo → that product (all its repos) → what agents may
learn.

**Already decided.** One org = one product (another product = another org, same name + suffix).
[spec-ontology.md](spec-ontology.md) is the *shape* of the brain. Other coding tools as a knowledge
source: **out of scope**. Constitution headings: **draft in F** (2026-09-05); locking them is later
Mode A.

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
| | Product picture includes diagrams (how the pieces fit) | **No** — parked; see E |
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

Exact file names, commit vs PR, and who may write the git file: later Mode A. Heading *content*
(what goes in each artifact): draft in **F**, still not locked.

---

## E. Product picture — diagrams

Vision, 2026-09-05. **Not built. Not a spec. Not Mode A.** Parked here so it is not pulled into
implementation.

The product brain’s “how the pieces fit” pages can include **Mermaid** diagrams. That is part of
the **product picture**, hosted once per product — the same object as D’s brain row. One map.
A later repo joins it as a building block; it does not start a second map.

A repo may keep a small local sketch of *this folder only* (build, test, what this service owns).
That is repo constitution, not a copy of the product picture.

When a feature changes how pieces connect, the before/after sits with the feature until it
**closes**, then the product map is updated (same rule as A1 / B1).

Do **not** put these diagrams in constitution spec-plans. Do **not** require a diagram in every
repo. The how-to (product constitution) stays text: how to work, not a picture of the system.

Which views get a diagram, and who signs them: later Mode A, with the brain’s view sections.

---

## F. Heading sets for the onboarding template

Vision draft, 2026-09-05. Derived by reviewing **this** repo’s `docs/constitution/product/` root
files (not `map/`, not `specs/`) and the separate `docs/product/` folder. **Not built. Not Mode A.
Not an ADR.** Exact file names, WikiSkill page list, commit vs PR: still Mode A.

### Why this repo has two folders named `product`

They share a word and answer different questions. Copy **neither** into a customer repo.

| Path | Question | Layer |
|---|---|---|
| [`docs/constitution/product/`](../constitution/product/README.md) | How should an agent work in *this* tree? | Workshop: product how-to **plus** repo facts, mixed in one folder |
| [`docs/product/`](../product/hitl-decision-model.md) | Who decides what, on *this* platform? | [ADR 0004](../decisions/0004-docs-layered-by-volatility-and-audience.md) “who decides” — personas, HITL gates, approval schema, journeys |

`docs/product/` is not a second constitution. It is also not the customer’s brain. For a customer
product, “who must sign” belongs in the **hosted how-to** (their gates), not as a copy of our
eight-persona dashboard model.

### Research already done — nothing new to invent

| Source | What it already settled |
|---|---|
| Discovery Mode ([`coding-tool-prompt.md`](../constitution/coding-tool-prompt.md) §1) | Four jobs: routing, knowledge, compounding skills, Always/Ask/Never |
| [phase-0/03](../constitution/specs/phase-0/03-product-constitution/spec-plan.md) | Those jobs stuffed into **one** `product-rules.md` with seven sections (overview, layout, knowledge map, data, API, guardrails, change-impact hints). Optional `memory-index.md` was specified and never built; `map/` replaced it |
| [knowledge-placement.md](knowledge-placement.md) | Three piles: **our process** (hosted, never in customer git) / **product docs** (hosted once per product) / **repo docs** (their git) |
| This file B2 / D | Product how-to vs repo file vs brain. Do not copy our `docs/` tree. Do not merge N repo rules files upward |
| [spec-ontology.md](spec-ontology.md) | Brain = arc42 pages. Constitution is not that graph |
| [constitution-management.md](components/constitution-management.md) | Old component sketch — **not** the plan |

**No research proposes extra root files** in `constitution/product/` beyond the four we have plus
`map/`. The gap is that those four **mix** product-wide how-to with this-tree facts. Split, don’t
add a fifth file.

### What each of our root files actually is

| File | Job today | Customer equivalent |
|---|---|---|
| `README.md` | Index and load order | Hosted how-to index |
| `product-rules.md` | Machine-parsed mix: overview + this-tree layout/data/API + duplicated guardrails + change-impact. Parser: `ProductRules` in `agent_core/context/codebase_map.py` | **Split.** Tree facts → git `AGENTS.md`. Shared rules → hosted how-to. Do **not** keep this seven-section mix as the lasting artifact (D) |
| `guardrails.md` | Always/Ask/Never with rationale. Mix of transferable (HITL, no speculative services) and this-repo (`db.py` router, graph reindex, N18) | Same split |
| `knowledge-architecture.md` | How to find things *here* (MCP graph, docs-bridge, CLAUDE.md routing) | Hosted: where the brain lives, that a code graph exists. Do not copy our indexes |
| `skills-handbook.md` | S1–S11 procedures for *this platform* | Hosted product skills (open/close a feature, who signs). Repo-only commands stay in `AGENTS.md` |

`map/` and `constitution/specs/` stay **ours** (wiring of this platform, and our spec lane). They
are not part of the customer template.

### Proposed artifacts (same three as D; headings filled in)

**1. In their git — repo constitution** (working name `AGENTS.md`)

- What this service owns (one paragraph)
- Folder layout (paths that exist *here*)
- Exact build / test / lint commands
- Rules only true in this tree (seams, data/API conventions, never-do for *this* stack)
- Known high-risk files or chains in this tree
- Pointer to the hosted how-to and brain

Do **not** put Always/Ask/Never that apply to every repo of the product. Do **not** put arc42. Do
**not** put our session process (Mode A/B, spec lane, core constitution).

**2. Hosted, once per product — product how-to** (WikiSkill set; agents load skills, not the wiki)

- Who must sign (gates that apply in every repo of this product)
- Always / Ask / Never that apply everywhere
- How a feature is opened and closed
- Recurring skills that apply everywhere
- Where the brain lives — pointer, not a copy

**3. Hosted, once per product — brain**

Signed arc42 pages plus a thin link map. Not this template. See [spec-ontology.md](spec-ontology.md)
and E. **This is the object that connects repos**, not the how-to and not a folder copied into
each git tree — see *Multi-repo* below.

**4. Never leave behind**

Our `constitution/00`–`99`, `coding-tool-prompt.md`, `specs/`, `status/`, `vision/`, `docs/product/`,
`constitution/product/map/`, a mixed `product-rules.md`.

### Multi-repo — the product folder is not the join

One org = one product; that product may have many repos
([knowledge-placement.md](knowledge-placement.md)). Those repos must share **one** how-to and **one**
brain. They must **not** each own a copy of `constitution/product/`.

**Which of today’s files is the shared one?** None of them, as a whole. Split by job:

| Content in the current workshop | Shared across repos of this product? | Where it should live |
|---|---|---|
| Who must sign; Always/Ask/Never that apply everywhere; how a feature opens and closes; product-wide skills | **Yes** | Hosted **how-to** (artifact 2) |
| What the product is; how the pieces fit; which service owns which building block | **Yes** | Hosted **brain** (artifact 3) — this is the join |
| Folder layout, build/test commands, this-tree seams, intra-repo change-impact, `map/` | **No** | That repo’s git file (artifact 1) |
| Our process (`constitution/00`–`99`, spec lane, this platform’s HITL eight-persona model) | **No** | Ours only; never in customer git |

Putting a `constitution/product/` folder into each repo and calling that “common knowledge” **fails
the join**. Copies drift. Most of the file is this-tree facts. There is no sibling-repo roster, no
“this service is building block X”, and nothing for an agent in repo B to load from repo A’s copy.

**What is built today (so the gap is concrete):**

| Object | Scope | Connects repos? |
|---|---|---|
| `product_profiles` + answers | **One per org** ([ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)) | **No** — interview record. Useful, not the how-to, not the brain (D) |
| `org_runtime_config`, `org_agent_settings` | Org | Config, not product knowledge |
| `repo_connections.product_rules_override` | **Per connection** | A starter `product-rules.md` body for the *next* ephemeral clone. A second repo does not read the first’s override |
| `baseline_sections` | **Per connection** (`UNIQUE(repo_connection_id, arc42_section)`) | A second repo starts its own 01/03/12 snapshot. It does not join the first brain |
| `section_correspondence_edges` | Per connection, repo-relative paths | Points at files in *that* tree only. No edge from a product section to two repos |
| Code graph / `codebase-map.json` | Per repo (isolated index) | Correct — code is not the product story. Two teams sharing a monorepo even get **two** indexes on purpose ([ADR 0067](../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)); that isolation is not the multi-repo-of-one-product problem |

So: the only org-wide knowledge object that exists is the **profile**, and it is the wrong object
for agents to share as “how we work” or “what this product is.”

**What is missing** for repos of one product to share knowledge and see each other:

1. **Subscribe, don’t copy.** Every `repo_connection` in the org loads the same hosted how-to and
   brain. The git file only points at them.
2. **First repo creates; later repo joins.** Connecting repo two adds this service as a building
   block on the existing brain (D). It does not mint a second `baseline_sections` 01.
3. **A building-block roster** on the brain: this connection realizes these arc42 §05 blocks (and
   §03 context edges). That is how an agent in the API repo knows a change hits the web app — by
   reading the product picture, not by opening the other repo’s `product-rules.md`.
4. **Cross-repo realization.** Correspondence today is `arc42_section → path in this clone`. A
   product section must be allowed to realize through files in **more than one** connection.
5. **Features that span repos** amend the product brain, not one connection’s snapshot. Close still
   waits until the feature is done (A1).

Do **not** invent the hosted how-to by merging each repo’s `product-rules.md` (B2). Do **not** share
code indexes across repos to fake a product picture. The picture is the brain; the how-to is the
constitution; the git file is this tree.

**How good is the current folder for this job?** Poor, by design of the Phase 0 guinea-pig file:
one repo, one `product-rules.md`, substring-matched into one PU run. It was never a multi-repo
join. The four-job split (routing / knowledge / skills / guardrails) is still the right *content*
shape once hosted and split from this-tree facts. The missing piece is the **subscription +
building-block roster**, not another markdown file in the folder.

### Recommendation — keep the folders separate; the brain is the join

Do **not** invent a third “repo mesh” or a sibling-repo section in either `product/` folder.
Connecting repos is a later **increment of the brain**, not a new subsystem.

| Now (built) | Next increment (vision) |
|---|---|
| Each connection has its own `baseline_sections` 01/03/12 | First repo creates the product brain; later repos **join** it as building blocks (D, roster above) |
| Each connection has its own code graph | Keep isolated — code is not the join |
| How-to lives mixed in this-tree `product-rules.md` | Hosted how-to, one set per product; git file points at it |

The how-to stays **the same rules** in every repo (subscribe). The brain stays **one picture** that
grows as repos are added. That is enough. A separate graph of repo-to-repo edges would duplicate
arc42 §03/§05 and go stale the same way a copied `product-rules.md` does.

### If the two `product/` folders stay separate — what each is missing

Neither folder should grow a “sibling repos” file. Gaps below are for **their own job**.

**`docs/constitution/product/`** (how to work in *this* tree) — four files + `map/` are the right
set. Do not add a fifth. What is actually missing:

- An explicit non-goal: this folder does **not** connect other repos (the brain does).
- The mix inside `product-rules.md` (product-wide rules vs this-tree layout/API) — a hygiene debt,
  not a new file. Lives until the hosted how-to exists.
- Open rows P-02 (default engine) and P-03 (duplicate guardrails) — local to this repo.
- A pointer to **our** brain: [`docs/architecture/`](../architecture/01-introduction-and-goals.md)
  (arc42). This platform is one repo, so the join question does not arise here.

**`docs/product/`** (who decides what on *this* platform) — four files are the right set
(personas, HITL table, approval schema, journeys). Do not add a fifth. What is actually missing:

- A folder README (index + “not the constitution, not the join”).
- Journeys and several HITL rows still read as ⬜ for gates that exist inside the Feature Dossier
  flow — staleness, not a missing concept.
- Open questions in `approval-model.md` (reject vs fail the run, gate vs conversation, expiry,
  serial vs parallel, waivers) — product decisions, not folder structure.
- A one-line scope: these gates are **org-scoped** (the product), not per-repo. That is already how
  approvals work; the folder never said it.

Do **not** put a building-block roster, a service map, or a sibling-repo list in either folder.
Those are brain pages.

### Still Mode A

Lock these headings. WikiSkill page list vs this heading list. File names. Commit vs PR. Who may
write the git file. Lock grain. Building-block roster shape (which brain sections a connection
joins, and whether correspondence may span connections).

---

## Not in this file

Lock grain. Constitution headings **as a locked decision** (Mode A) — a *draft* is in F. Other
coding tools. A wiki above the product. File occupancy (A2) is runtime, not a second docs pile.
