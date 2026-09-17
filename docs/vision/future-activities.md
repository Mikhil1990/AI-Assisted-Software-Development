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
Repo constitution = this tree only — **hosted per repo connection and materialized into the working
tree per run, not committed to their git** (placement decided 2026-09-05; the original wording said
"in their git"). Do not merge N repo rules files to invent a product constitution.

**Scheduled as a build, 2026-09-10 — unit D18**
([ADR 0112](../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md),
spec [phase-d/27](../constitution/specs/phase-d/27-skills-compiled-from-completed-work/spec-plan.md)):
**one digest and one wiki per product, one compiled skill per agent** — the agent is the gate, because
the skill layer is the only one of the three that enters a context window. The digest is ADR 0049's
existing session digest *promoted*, not a second record; the compile fires **only** when a work
execution reaches a terminal state (`dossiers.work_kind` is the type; approve and `kill` qualify,
`hold` does not); and a compiled skill is an unsigned `observed` object that no approval ever blocks
on. Still vision until the spec's four task files are built.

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
| Short **repo** file | **Hosted, one per repo connection** — materialized into the working tree at run time, **never committed** (decided 2026-09-05) | **Narrowed 2026-09-05 — see F item 1 for the five sections.** Exact build/test/lint commands, what must be running before they work, the rules only true *here* (including what is dead or generated), the verify command, and a header pointing at the hosted set. **Not** folder layout, **not** a description of what the service owns, **not** any block or seam name. Working name of the artifact: **repo profile**; `AGENTS.md` is how it renders in the tree. Their own `AGENTS.md` / `README.md` / `CONTRIBUTING.md` are **read and mirrored, never written**. |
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
| Write `AGENTS.md` (or any repo constitution) **into their git** | **No — and decided 2026-09-05 that we never will.** What is wanted instead is a hosted repo profile materialized per run; `repo_connections.product_rules_override` is already that mechanism, carrying the wrong contents |
| One hosted how-to every repo uses | **No** |
| Second repo joins the same brain | **No** |
| Feature close updates brain + how-to | **No** |

**Updated 2026-09-05** (repo-document brainstorm, docs lane — a recommendation, not an ADR). The
repo file's **structure, the two conflicts the brain decision raised, and its write path** are settled
as a recommendation: see F's *Proposed artifacts* item 1 and the session record in
[status/agent-context.md](../status/agent-context.md). In one line — the repo file holds **only what
neither the hosted brain nor the repo's own code index can supply**: the commands, their
preconditions, the local rules that rank or forbid what an index can only enumerate, and the exit code
that means done. It **names no block and no seam**, it is **never signed or versioned**, and its
freshness signal is a **check** (the commands run or they do not), not a signature. It does **not**
update at feature close.

**Placement decided the same day, and it is hosted.** **We write nothing into a customer's git.** The
repo file is a hosted object per `repo_connection`, materialized into the working tree at run time and
never committed — which is what `repo_connections.product_rules_override` already physically does, with
the wrong contents. A repo that already has its own `AGENTS.md` keeps it untouched; we add our header
and our own materialized folder, **suffixed** if the name collides. The customer **edits the hosted
file freely in the web app, with no approval gate** — that is what turns a drafted file into a
human-written one, which is the only variant research found to help. Staleness is caught by **running
the commands** the file names, in the developer's own runtime or the customer's CI — **never on our servers** (**settled 2026-09-17
by [ADR 0153](../decisions/0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) §5**:
customers keep their own CI/CD and we only read; running a repo's commands executes its code, which
[ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md)
§2 keeps off our infrastructure), riding runs we
already make rather than on a schedule. This **reverses**
[knowledge-placement.md](knowledge-placement.md)'s "GitHub is source of truth for code *and* the repo
constitution" — git is now source of truth for **code only** — and it is reconciled there.

**Accepted cost:** a developer in their own checkout, without our runtime, sees nothing we wrote.

**Mode A closed 2026-09-05** — [ADRs 0096–0098](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
and spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md), six task files. The
three items this paragraph used to carry as open are decided: the guardrail writer becomes a **hosted
profile update** and `policy_guardrail_pr` is retired loudly (ADR 0097); the materialized path is
**`.sdlc-agent/AGENTS.md`**, colliding to `.sdlc-agent-vyomgrid/` then `-2`, `-3` (ADR 0096 §6); and a
local coding tool reaches it because **materialization is the tool-neutral base path**, with a plugin
`SessionStart` hook as an affordance on top that carries no capability of its own (ADR 0096 §7).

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

**1. The repo constitution — hosted, materialized per run** (working name **repo profile**; renders as
`AGENTS.md` in the working tree)

> **Placement decided 2026-09-05: not in their git.** The heading below read *"In their git"* until
> that session. It is a hosted object per `repo_connection`, written into the working tree at run time
> and never committed. See §D.

**Revised 2026-09-05** — the six-heading draft below it was cut to **five sections, ~80 lines / ~500
words, one of them generated**, after research showed that two of the original six are supplied by
something else and measurably harmful to repeat. The principle: **only what neither the hosted brain
nor this repo's own code index can supply.**

| # | Section | Origin | ~Lines | Content |
|---|---|---|---|---|
| 0 | **Header** | **generated** | 5–6 | Product, repo, connection id, URL of the hosted how-to and product picture, date + SHA of the last index build. *(No `BEGIN/END GENERATED` markers — a hosted, versioned document has no behind-our-back hand-edit to protect against.)* |
| 1 | **Commands** | authored (tool-seeded) | ~10 | Exact install / build / test / *one* test / lint / typecheck invocations |
| 2 | **Before those work** | authored | ~5 | Services to start, env vars, fixtures, containers |
| 3 | **Only true here** | authored | ~15 | Conventions an index cannot rank, plus deprecations, dead trees, generated paths |
| 4 | **Do not touch** | authored | ~8 | Generated dirs, vendored trees, files under an external contract |
| 5 | **Verify** | authored | ~4 | The one command whose exit code means done in this tree |

**Cut from the earlier draft:** *folder layout* (the code index has it, and repository overviews were
measured to give no navigation benefit) and *what this service owns* as prose (that is the brain's
§05, and the copy D/B2 forbids — it survives only as the header's identity line). **Added:**
preconditions, and verify. *Rules only true here* is **split** into conventions and do-not-touch so the
sharpest content is not buried. Section order and length are authoring hygiene, not measured effect — a
factorial study of file size, position, architecture and adjacent-file conflicts found **null on all
four**.

Do **not** put Always/Ask/Never that apply to every repo of the product. Do **not** put arc42. Do
**not** put our session process (Mode A/B, spec lane, core constitution). Do **not** name a block, a
seam, an identifier or a consumer — the hand-off carries those, current and version-stamped, and
`block_realizations` already maps a block to a path in this tree. Do **not** repeat what the repo's own
docs already say: redundancy with existing documentation is the measured harm, and the verbatim mirror
(`doc_mirror_files`) is what the drafting pass subtracts against.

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

> The brain's own statement — problem, target, and what exists today — is
> [the-product-brain.md](the-product-brain.md). This section stays as the folder-by-folder
> working; read that file first for the shape.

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

**Closed 2026-09-05** (brainstorm session, docs lane — decided, not an ADR): **grain** is the arc42
section at product scope, and the **building-block roster shape** is `product_blocks` /
`product_seams` / `seam_consumers` / `block_realizations`, with §05's prose *generated from* those
rows and correspondence generalized to `block_realizations` so it may span connections. The structure
and every question it closed live in [the-product-brain.md](the-product-brain.md) § *The structure*.

**Closed 2026-09-05, second session** (repo-document brainstorm, docs lane — decided as a
recommendation, not an ADR; record in [status/agent-context.md](../status/agent-context.md)). The two
conflicts the brain decision added are both answered:

- **May `AGENTS.md` name blocks or seams? No** — not one block key, seam identifier or consumer. Level
  2 connects to its own tree through the **hand-off** (a stored document stamped with the §05 version
  it was cut from) and through **`block_realizations`** (connection ↔ block ↔ path), both of which the
  brain decision already settled — so answering this costs no new object. Naming them in git would put
  a per-repo copy of the roster in every customer tree, which is `catalog-info.yaml`, whose staleness
  is the #1 documented developer-portal failure mode. Accepted cost: someone browsing the repo outside
  a platform session cannot see how it fits the product, and a level-2 session degrades to
  this-tree-only if the hosted side is unreachable.
- **Is a repo file signed or versioned like a brain section? No — it is checked.** Its freshness signal
  is executable: the file is stale iff a command it names fails or no longer exists. A signature needs
  a version to sign against and git's version is the customer's to move;
  [ADR 0075](../decisions/0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
  Decision 2 already refused ratification machinery for customer-authored files, and `AGENTS.md` is
  more customer-owned than the mirror, not less; and signing would create a **third** mandatory human
  touchpoint, which the brain decision capped at two.

**Also settled there:** the relationship to the mirror (**subtracted from**, not derived from —
redundancy with existing docs is the measured harm), and that the file does **not** update at feature
close.

**And six placement/ownership questions the user answered the same day** (decisions, still not an ADR):

| Question | Answer |
|---|---|
| Write into the customer's git? | **No — hosted, materialized into the working tree per run** |
| A repo that already has an `AGENTS.md`? | **Leave theirs untouched, add our header.** Our docs stay ours; on a folder-name collision, **suffix ours** |
| Build/test commands per product or per repo? | **Per repo** — amends [ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)'s grain |
| How is staleness noticed? | **Run the commands and check** — in the execution runtime, riding existing runs, no scheduler |
| Does this reverse `knowledge-placement.md`? | **Yes** — git is source of truth for **code only** |
| Can the customer edit the hosted file? | **Yes, freely, no approval gate** |

**What those answers delete:** the pull-request write path, commit-vs-PR, **push scope** (X3 is still
needed to *clone* a private repo; nothing needs push), the `BEGIN/END GENERATED` marker machinery and
the hand-edit round-trip it solved, and bot-PR fatigue as a design constraint. **What they simplify:**
`repo_connections.product_rules_override` is not retired — it is *already* the mechanism, and the
change is a rename plus new contents. **What they refine:** the repo file is **versioned but not
signed** (content hash, free, same row shape as `baseline_sections`); the original "not versioned"
argument rested on git ownership and dies with it, but the conclusion holds because an executable check
makes a signature redundant.

**Closed 2026-09-05, third session** — Mode A for unit **D9**, ending in
[ADRs 0096–0098](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
and spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md). Every mechanic this
paragraph listed is decided: the policy-guardrail writer becomes a hosted profile update and
`policy_guardrail_pr` is retired loudly (0097 §1/§2); the materialized path is `.sdlc-agent/AGENTS.md`
with an explicit collision-suffix ladder (0096 §6); a local coding tool reaches it because
materialization is the tool-neutral base path and the plugin hook only points (0096 §7); invocation
failure (127/126, unresolvable command) means the profile is stale while a test that ran and failed
never does, with ambiguity defaulting to "the tests fail" (0098 §2); `ProductRules` is retargeted and
collapsed, not deleted, and `templates/pu_context.py`'s duplicate collapses with it (0097 §3); the
growth check is **>150 lines or an off-template heading → a note on the run**, never an approvals row
(0098 §4); one profile per **connection**, not per `scan_root` (0096 §1); the file is `AGENTS.md` and
**no `CLAUDE.md` is rendered** (0096 §6); and `agents` — plus `claude` — join
`DOC_MIRROR_TOPLEVEL_PREFIXES` (0096 §3).

**No longer open — closed 2026-09-10 by unit D18.** The **WikiSkill page list for artifact 2**, the
hosted product how-to, is fixed by
[ADR 0112](../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
§6 at **six page kinds** — the five authored ones drafted at §B2 above, plus one **compiled** *"what
executing `<kind>` work has taught us"* page per work kind observed. Nothing in D9 covered it; spec
[phase-d/27](../constitution/specs/phase-d/27-skills-compiled-from-completed-work/spec-plan.md) builds
it (not yet built).

**The gap the brain session did not name is also closed** — by D8, not here: the onboarding interview is
product-scoped ([ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md),
one profile per org) while `build_command` / `test_command` / `package_manager` / `primary_language`
were repo-scoped facts this file needs. **Answered by [ADR 0095](../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)**
(ontology v2, a `repositories` `record_list` carrying url / role / build / test per repository, with
the product-level fields demoted to monorepo shorthand). D8 owns that decision; D9 consumes it.

**Hard prerequisite, narrowed by the hosted decision:** unit **X3** is still required — a private repo
cannot be onboarded at all, because `RepoOnboarder._clone` runs a bare `git clone --depth 1` with no
credential injection. But **push scope is no longer needed anywhere**, which was the larger half of the
original blocker.

---

## Not in this file

~~Lock grain.~~ **Closed 2026-09-05** — see [the-product-brain.md](the-product-brain.md) § *The
structure*. Constitution headings **as a locked decision** (Mode A) — a *draft* is in F. Other
coding tools. A wiki above the product. File occupancy (A2) is runtime, not a second docs pile.
