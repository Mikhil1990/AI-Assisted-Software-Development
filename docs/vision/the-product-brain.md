# The product brain

Vision, 2026-09-05. **Not built.** Its structure is now decided and specified —
[ADRs 0092–0095](../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
and spec [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
(unit **D8**, Mode A closed 2026-09-05) — but **no code exists**, and nothing in this file may be read
as shipped. This file states the problem, the target, and today's reality in one place. Artifact shapes and headings stay in
[future-activities.md](future-activities.md); the long-term document ontology stays in
[spec-ontology.md](spec-ontology.md).

---

## What the brain is

**One picture per product: what it is, how the pieces fit, which repo realizes which piece.**

One org = one product ([ADR 0067](../decisions/0067-each-team-is-its-own-org-there-are-no-sub-orgs.md)).
That product may have many repos. They share **one** brain and **one** how-to; each keeps its own
hosted **repo profile** and its own code index ([ADR 0096](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)).

Three objects, kept apart:

| Object | Scope | Answers |
|---|---|---|
| **Brain** | Product (org) | What is this product, how do the pieces fit, who owns which piece |
| **How-to** (product constitution) | Product (org) | Who signs, Always/Ask/Never, how a feature opens and closes |
| **Repo profile + code index** | One repo | Build/test commands and their preconditions, local negative knowledge, what not to touch, the verify command. **Never a `product_seams` row** — an intra-tree import boundary is a local convention; a cross-block seam contract arrives in the hand-off ([ADR 0096](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md) §2). Layout is the index's, not the profile's |

---

## The realization that changes the design

**The brain is a layer that gets queried during work — not a shelf of documents read at the start.**

- **Deciding what to build** (Mode A shape) asks the brain: what does this product already do,
  which pieces does this request touch, who has to sign.
- **Mid-build** (Mode B shape) asks the brain again: what is the contract I must not break, who
  owns the other side of this seam, which other repo is affected.

Repos never talk to each other. Every cross-repo question and answer goes **through the brain**.
That keeps it auditable, signed, and free of N² coupling — and it means the brain must be
**queryable and current**, not merely well written.

---

## Problem statement

1. **There is no product-level object.** Everything built today is scoped to one repo connection.
   A second repo starts a second story instead of joining the first.
2. **Nothing says which repo realizes which piece.** An agent in the API repo cannot learn that its
   change reaches the web app.
3. **Seam detail is not recorded.** We can say two pieces connect; we cannot say what the contract
   is, who owns it, or who consumes it — so we cannot tell a repo what it must not break.
4. **Mid-execution discoveries have nowhere to land.** When a repo finds the plan was wrong, there
   is no path that updates the truth and re-notifies the other repos.
5. **Prose does not dispatch.** A page a human can read is not the same as a table a planner can
   join. Description and dispatch are different jobs.

---

## Where we want to be

- **Subscribe, don't copy.** Every repo connection in the org loads the same brain and how-to. The
  **repo profile** points at them; it never holds a copy — and since 2026-09-05 the profile is hosted
  rather than a file in the customer's git, which makes this *more* true, not less
  ([ADR 0096](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)).
- **First repo creates, later repos join.** Connecting repo two adds a building block to the
  existing brain. It does not mint a second product story.
- **The roster is data.** Which connection realizes which building block, many-to-many: one block
  may span repos, one repo may own several blocks.
- **Seams are recorded with owner and consumers.** Enough for a repo to be told, precisely, what it
  must honour and what it must not break.
- **A feature is decided before it is dispatched** — see *How a feature moves* below.
- **What actually happened flows back.** After a feature closes, the brain learns which pieces were
  really touched, so the next fan-out is more accurate.

**Steady state and in-flight stay separate.** The brain says what *is*; a feature in progress says
what *will be*. The in-flight delta folds into the brain only at close
([future-activities.md](future-activities.md) §A1/§B1).

---

## How a feature moves — decisions first, in two levels

A feature request is **decided twice before any code**, once at product level and once per repo.
Each level is a decision session in this repo's sense: it ends at answers, not code.

| Level | Who runs it | Decides | Ends with |
|---|---|---|---|
| **1 — Feature** | The brain, on first receipt | Which pieces this touches, which repos execute what, what a human must clarify, who signs | A feature spec: scope per repo, seams involved, gates |
| **2 — Technical** | Each affected repo, against its own code index | How this repo does its slice | A technical spec, then task files |
| **3 — Build** | Each repo | Nothing — decisions are closed | Code, verified per task |

**The brain orchestrates level 2; it does not perform it.** It hands each repo its slice and the
seam contracts it must honour, then the repo decides locally. The brain never knows another repo's
file paths.

**Human clarification belongs at level 1**, while it is cheap. Ambiguity found there is a question;
ambiguity found at level 3 is rework.

**Level 3 may call back to the brain, but only for the unforeseen.** A repo that discovers the plan
was wrong raises a change against the seam; it lands in the existing approvals queue, assigned to
that piece's owner; on approval the truth is updated and every affected repo is re-notified. This
is a real path, not a failure path — but it should be rare.

### The benchmark

**How often level 3 has to call back to the brain is the measure of how good levels 1 and 2 were.**

A callback means something knowable was not decided while deciding was cheap. Falling callback rate
means the brain's picture, the roster and the seam records are getting good enough to plan against.
It is the one number that tells us whether this design is working, and it is measurable from the
moment callbacks route through the approvals queue rather than through conversation.

Callbacks never go to zero — genuinely new information exists. The goal is that a callback is
*news*, not a symptom.

**It is now measurable** (unit D8, spec phase-d/17 `tasks/09`, built 2026-09-06). A `seam_change`
approval *is* the callback — `GET /api/products/{id}/benchmark` reads them straight off the
`approvals` table, grouped by feature, with a separate tally for the ones an unrecorded consumer
caused. It is read alongside, never instead of, the `predicted`-vs-`actual` comparison — a
`dossier_touches` row is written for both `predicted` (at level 1) and `actual` (at close), so a
plan that was never asked about and a plan that was silently ignored no longer read the same. Both
signals are a measurement, never a gate — nothing in the codebase blocks, warns on, or auto-resolves
against either number.

---

## What exists today

Real objects, and whether they connect repos:

| Object | Scope | Connects repos? |
|---|---|---|
| `product_profiles` ([ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)) | **Org** | No — an onboarding interview record; the only org-wide knowledge object that exists |
| `org_runtime_config`, `org_agent_settings` | Org | Config, not product knowledge |
| `baseline_sections` ([ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)) | Per connection | No — repo two starts its own story |
| `section_correspondence_edges` | Per connection, repo-relative paths | No — a section cannot realize through two repos |
| `dossiers` (the work object) | Per connection | No |
| `repo_connections.product_rules_override` | Per connection | No |
| Code index / `codebase-map.json` | Per repo | Correctly not — code is not the product story |

**Sections derived today: 01, 03, 12, 11, 10** (`agent_core/baseline_deriver.py`).
**§05 — building blocks — is not among them**, and §05 is exactly the section the roster needs.

What already works and should be reused rather than rebuilt: per-section versioning by content
hash, human ratification with staleness ([ADR 0035](../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md),
[ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md)),
the approvals queue with assignment and aging, and the Feature Dossier as the work object
([ADR 0040](../decisions/0040-feature-dossier-is-the-work-object-greenfield-gets-a-vision-section.md)).

---

## The gap, stated plainly

Not a new subsystem. Everything below sits inside arc42, the dossier, and the approvals queue we
already have.

1. Lift the brain from **per connection** to **per org**.
2. Add **§05 building blocks** and a **connection ↔ block roster**, as data.
3. Record **seams with owner and consumers**.
4. Let a section **realize across more than one repo**.
5. Run a **feature-level decision pass** on receipt, ending in a per-repo hand-off.
6. Route **mid-flight change** through the approvals queue, then re-notify.
7. **Count the callbacks** — the benchmark is worthless unless they are recorded.

**Do not** build a repo-to-repo mesh, merge code indexes across repos, or invent the how-to by
merging each repo's rules file — all three duplicate the brain and go stale
([future-activities.md](future-activities.md) §B2).

---

---

## The structure — decided 2026-09-05, now carried by ADRs 0092–0095; built 2026-09-06 (unit D8)

A brainstorm session (docs lane, stream `agent-context`) settled the shape and every question this
file previously left open. The session record, with the research behind it, is
[status/agent-context.md](../status/agent-context.md).

> **Mode A closed 2026-09-05.** Everything below is now carried by
> [ADR 0092](../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md)
> (product scope, §05, who signs), [0093](../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)
> (blocks, seams, the cut), [0094](../decisions/0094-a-feature-is-decided-twice-the-level-1-gate-and-the-callback-benchmark.md)
> (decide twice, the benchmark) and [0095](../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)
> (ontology v2), and specified as [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md)
> with nine task files. **The ADRs are now the authority; this section is the narrative behind them.**
> **Built 2026-09-06** — all nine task files across five sessions (B1–B5), unit D8, spec
> [phase-d/17](../constitution/specs/phase-d/17-product-brain-and-block-roster/spec-plan.md).
> This section is now a record of what shipped, not a plan for what to build.

### One signed grain, one addressed grain

**The arc42 section — lifted from repo-connection scope to product scope — is the only thing that is
signed, versioned and goes stale** ([ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
§1/§2 unchanged; only its §3 connection scoping is superseded). **Blocks and seams are rows, not
prose, and are never individually signed.** Each belongs to exactly one section and inherits that
section's owner and staleness.

**§05's prose is generated from the block and seam rows**, through the input-gated pass
([ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)).
Table and page therefore cannot disagree — the same one-source/many-renderings discipline
[ADR 0051](../decisions/0051-derived-doc-views-are-generated-from-one-source-and-ledgers-are-indexed-not-trimmed.md)
already applies to build status. Adding a block moves the input document → re-draft → content hash
moves → version bumps → the built staleness pass flags whoever signed §05. **Roster- and seam-level
staleness at section-level signature cost.**

### Objects

| Object | Grain | Signed? |
|---|---|---|
| `baseline_sections`, re-keyed `UNIQUE(product_id, arc42_section)` | arc42 section, per product | **yes — the only signed object** |
| `product_blocks` — `block_key`, name, one-line purpose, `kind` (`service｜app｜library｜datastore｜job｜external`), owner persona | a part of the product | no — covered by §05 |
| `product_seams` — `seam_key`, **exactly one** `provider_block_key`, `contract_kind`, `identifier` (the real route prefix / topic / table / package), owner persona, stability, DDD `relationship` | a contract between parts | no — covered by §05 (internal) or §03 (crossing) |
| `seam_consumers` — plus **`evidence` ∈ `derived｜declared｜unknown`** | who calls it | no |
| `block_realizations` — connection ↔ block ↔ path | which repo builds what | no — generalizes `section_correspondence_edges` |
| `dossiers` re-scoped to product, plus `dossier_touches` (`predicted`｜`actual`) | the feature | gates unchanged |

**A seam is a node, not an edge** — one provider, N consumers. An edge cannot carry a contract's
identity, owner and consumer list; this is why Backstage models `API` as its own kind.

### Five typed links, and one deliberately cut

`realizes` (connection→block) · `provides` (block→seam) · `consumes` (block→seam) · `describes`
(section→block｜seam) · `touches` (dossier→block｜seam｜section).

Cut: authored correspondence — see [spec-ontology.md](spec-ontology.md) § What ADRs 0092–0095 do.

### Seams live in neither §05 white-box nor §08

They are their own rows, *described in* §05 when both sides are internal and *rendered into* §03 when
one side crosses the product boundary. §08 is crosscutting **concepts**; a seam is not a concept.

### How repos arrive

**The target case is an existing PoC going to MVP/production, several repos, connected at once** —
not "repo two joins later." One **first import**, ordered **all backends → database → frontend**.
That order is a **suggestion, not a rule**: an upfront HITL question asks how many repos there are and
which is backend / frontend / database / other, and the order derives from those answers. This is
extra fields on the built onboarding interview
([ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)),
not new machinery. **Conflicts stop the import; the tool generates options, the human picks.**

### Who signs

**Assigned per question, to any persona** — UI/UX → Product Manager, infra/data → Architect,
code/tech → Tech Lead. **No org-level persona slots are required**: this reuses the built per-dossier
assignment (`dossiers.claims_json`, [ADR 0050](../decisions/0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)).
The only gap is vocabulary — `architect` is not yet an allowed persona value.

### The two human touchpoints, and the benchmark

**A human sits in every level-1 feature request** — the pass never self-answers. **At close, when
`actual ≠ predicted`, a question goes to whoever signed**: *"we expected X, the code did Y — fine, or
is something wrong?"* **The code wins the text; the human's answer decides whether it scores against
the metric.** Mirror for the text, contract for the accountability — drift is never silent.

That comparison is what makes the benchmark honest: a low callback count alone cannot separate *"the
plan was right"* from *"the repo went its own way and never asked."* **Low callbacks + `predicted ≈
actual` = real success.** Denominator: per feature, with a separate tally of callbacks caused by an
unknown consumer.

**Exactly two mandatory human touchpoints per feature** — level-1 decision, closing go/no-go
([ADR 0250](../decisions/0250-the-close-asks-no-drift-question-what-the-work-did-not-meet-goes-into-the-digest-and-the-two-human-stops-are-level-1-and-go-no-go.md)
replaced the close-time drift check; the difference goes into the session digest).
That pair is the design's throughput limit, and it is deliberately not three.

### Settled details

- **Level 1 is a gate on the front of the existing dossier flow**, not a new session kind.
- **A seam change gets its own approval type**, with a human-ticked *"does this break existing
  callers?"* — the platform stores identifier/owner/consumers, never the schema, so it cannot compute
  breakage. Ticked ⇒ every consuming connection is notified before it lands.
- **A per-repo hand-off is a stored document, stamped with the §05 version it was cut from** — not a
  transient message. Prerequisite for the callback count meaning anything.
- **Block grain rule of thumb:** *one block = one deployable thing, or one datastore, or one external
  system.* Grain is a **bounded noise cost, not a headline risk** — level 1 must be correct and
  **over-inclusive**, and level 2 re-decides in the repo against that repo's own code index. The one
  case level 2 cannot fix is a block that **spans two repos**; the rule of thumb mostly prevents it.
- **The headline risk is the unknown-consumer list.** Level 2 cannot catch a missing consumer, because
  it sits in a repo nobody is looking at. Hence: an unrecorded consumer list must read **"unknown —
  human check"**, never "no consumers".

### Change order, when this is scheduled

1. Lift `baseline_sections` to product scope (needs its own ADR). 2. Add the four tables; retire
`section_correspondence_edges` into `block_realizations`. 3. Make §05 derivable — new
`prompts/baseline/05/`, `"05"` into `BASELINE_SECTIONS`. 4. Re-scope dossiers, add `dossier_touches`.
5. The level-1 gate. 6. The `seam_change` approval type. 7. The callback counter.

---

## Mode A is closed — what is left is Mode B

**The structure above is decided and is now on the record as
[ADRs 0092–0095](../decisions/0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md).**
The three mechanics this section used to list as open were settled in the 2026-09-05 Mode A session:

- **The ADR set and its supersede relationships** — four ADRs. [ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
  **§3's connection scoping is superseded**; its §1, §2, §4 and §5 survive verbatim.
- **`architect`** is added to `DOSSIER_PERSONAS` as an **assignable slot** — no org-level slot, no
  sixth dossier gate, and **no UX persona** (spec-ontology makes UX *consulted*, never accountable).
  Because ADR 0047 §1 survives, derivation never queues a signature, so **an org can onboard with no
  Architect named** — the recorded "nobody can sign §05" blocker was one missing string, not a wall.
- **The task breakdown** — nine task files, three migrations, six new tables, two new approval types.

The [ADR 0077](../decisions/0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
interview amendment was decided in the same session, once, as
[ADR 0095](../decisions/0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md):
ontology **v2**, a `record_list` `repositories` field carrying `url`/`role`/`build_command`/`test_command`,
with the v1 product-level build/test fields demoted to monorepo shorthand. **Unit D9 consumes it and
must not re-decide it.**

**Repo-level documents are a separate lane, and its Mode A is closed too.** A sibling brainstorm the
same day (2026-09-05), plus eight user decisions and a third Mode A session, produced
[ADRs 0096–0098](../decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
and spec [phase-d/18](../constitution/specs/phase-d/18-repo-profile/spec-plan.md) (unit **D9**, six task
files). The **repo profile** holds only what neither this brain nor a repo's own code index can supply,
it **names no block and no seam**, it is **versioned by content hash but never signed**, and it is
**hosted, one per repo connection, materialized into the working tree at `.sdlc-agent/AGENTS.md` on
every run and never committed to the customer's git**. The two loose wordings this section used to flag
— "the git file points at them" in § *Where we want to be*, and "this tree's seams" in § *What the brain
is* — are **corrected above** rather than left to coexist with a second reading.

**Nothing in D9 contradicts the structure above**, and it relies on two of its objects: the
version-stamped hand-off and `block_realizations` carry exactly what the profile deliberately omits.
D9 **consumes** ADR 0095 and re-decides nothing. See
[future-activities.md](future-activities.md) §D/§F and
[status/agent-context.md](../status/agent-context.md).
