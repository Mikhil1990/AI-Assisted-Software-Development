# Product Vision — why this platform exists

Long-term framing, written 2026-08-22. **Not** the near-term build spec, and nothing here is claimed
as built — for what exists today see [status/current-implementation.md](../status/current-implementation.md)
and [status/direction-wedge.md](../status/direction-wedge.md).

This is the topmost of the vision documents, and answers a different question from the others:

| Document | Answers |
|---|---|
| **product-vision.md** *(this file)* | **Why** build this at all — the thesis, the bet, and what would prove it wrong |
| [objective.md](objective.md) | **What** the platform is made of — delivery layers, the ~20-agent catalog |
| [spec-ontology.md](spec-ontology.md) | **How** intent is represented and negotiated — the arc42 document layer (**product brain** shape) |
| [knowledge-placement.md](knowledge-placement.md) | **Where** those documents sit — process vs product vs repo, hosted vs git (2026-08-29; not built) |
| [future-activities.md](future-activities.md) | **What still to pursue** — brain vs constitution, what connecting a repo should leave behind, feature-close updates (2026-09-04; not built) |

Sections marked **⟨thesis⟩** are the founding argument as stated. Sections marked **⟨analysis⟩** are
consequences and risks drawn out from it — they are reasoning about the thesis, not part of it, and
can be argued with independently.

---

## 1. The problem ⟨thesis⟩

**Coding tools alone have not moved productivity as much as expected — because writing the code was
never the slow part.**

Once everyone agrees on what is needed, writing the code is *fast*, and agentic coders make it
faster still. Those tools work. The delivery cycle has still not compressed the way that predicts,
because the two things that actually consume it sit on either side of the code, not in it:

- **Before the code — getting to "what is needed."** Getting the people who know different things —
  product, domain, architecture, security, ops, design, QA, business — into sync on what "it" is;
  deciding whether it's worth building now; discovering late and expensively that a decision in one
  area invalidated a decision in another; re-establishing context that existed but wasn't written
  down anywhere retrievable.
- **After the code — getting it deployed and adopted.** A feature that works in a local system still
  has to clear the deployment pipeline and everything around it: infra, release sequencing, ops
  readiness, security sign-off, rollback plans, and the same set of stakeholders who were never in
  sync in the first place. This half is routinely underweighted and is where "it's built" and "it's
  live" drift weeks apart.

Making code appear faster leaves both of these untouched. Worse, it can make them harder: more code
produced against unsettled intent means more rework when the intent settles, and more built features
queued against an unresolved deployment story.

The bet in §2 is that agents can carry the *work* of both halves — drafting, gathering context,
chasing consistency, preparing the deployment — and hand stakeholders the decisions to make, so the
agents are working on the stakeholders' behalf rather than the stakeholders working the process.

## 2. The bet ⟨thesis⟩

**The future is not people writing code. It is people managing specs, with agents doing the
execution.**

A *spec*, here, is deliberately broad: **any persona-owned document expressing intent or a decision
in that persona's domain.** Not a requirements document, not a ticket — the artifact through which a
role exercises its judgment.

| Persona | Owns decisions about |
|---|---|
| **Product Manager** | Product and feature intent |
| **Business Stakeholder** | Whether this is worth building, at this priority — and later, whether what got built is worth shipping |
| **UX Designer** | Interaction and design intent |
| **Tech Lead** | *What needs to be spec'd, and by whom* — routing and triage, not a document of its own |
| **Architect** | Architecture decisions |
| **Developer** | Implementation approach |
| **QA / Test Owner** | What "correct" means and how it's proven |
| **Security / Compliance** | Constraints that are not negotiable |
| **SRE / Ops** | How it runs, deploys, and degrades |
| **Domain Expert** | Business rules and edge cases |
| **Customer Success / Marketing** | Market fit and adoption readiness |

Humans make the decisions. Agents draft, gather context, execute, and verify. Coding tools,
documentation systems, and cloud deployment plug in **underneath** as executors — they are inputs to
the platform, not the product.

## 3. The shape of the problem is a graph, not a queue ⟨thesis⟩

These personas are interconnected. A decision in one area routinely needs feedback from others: an
architecture decision needs business sign-off on cost and a security opinion on exposure; a product
intent change needs QA to say whether it's testable and ops to say whether it's operable.

That is a **dependency graph of documents**, not a flat approval inbox. An inbox asks *"who signs
this?"* A graph answers *"what else does this touch, what did it just invalidate, and who now has to
look again?"* — which is the question that actually costs teams their cycle time.

**The platform's job is to be the connective substrate for that graph.**

## 4. The lifecycle bookends ⟨thesis⟩

Personas do not each appear once, in order. The strong ones appear twice, at both ends, with
genuinely different questions:

| Persona | Early engagement | Late engagement |
|---|---|---|
| Business Stakeholder | *Is this worth building, at this priority?* | *Now that it's real — is it worth shipping?* |
| Customer Success / Marketing | *Is there a market, before build cost is spent?* | *Is the org ready to launch and support it?* |

The late engagement is a **separate decision instance**, not the same document left open. It can raise
objections the early one had no way to anticipate, because the thing now exists.

Early-lifecycle engagement for Customer Success / Marketing is the non-obvious half: GTM feasibility
belongs *before* architecture, not only after release.

## 5. Bookending is the general mechanism ⟨analysis⟩

Once stated for two personas, the pattern turns out to be general rather than special:

- Product Manager sets intent, then accepts against it
- QA sets quality targets during design, then validates against them
- Architect decides, then reviews what incidents revealed about that decision

The mechanism is **one persona, two engagements with the same document at different ratification
points**. Modeling it as a property of two special personas would understate it and produce a
lopsided design. This is why [spec-ontology.md](spec-ontology.md) treats lifecycle stage as a
*projection* over unsettled documents rather than a pipeline cursor — a persona re-engaging is normal
traffic, not an exception path.

## 6. What makes this defensible ⟨analysis⟩

A document graph is only worth building if it does something a wiki plus an approval queue cannot.
Three things qualify:

### 6.1 Staleness propagation

When an upstream document changes, every downstream decision ratified against the old version becomes
**stale** — still signed, but signed against something that no longer holds. Naming those, with the
delta, and routing them back to the accountable persona is the core capability. It is the same
computation as blast-radius analysis over a call graph, run over a document graph instead — and this
platform already does the code-graph version.

Critically: re-ratification must be a **delta review**, not a full re-read. Without that, the graph
generates more work than it saves and people route around it.

### 6.2 The join to code

Documents that point at the code realizing them make two otherwise-impossible questions answerable:
*these files changed — which decisions are now unverified?* and *this decision changed — what has to
move?* This repo already runs the mechanism (`codebase-map.json`, the docs↔code bridge index) against
its own architecture docs. The long-term product is that mechanism pointed at a customer's product.

This is also the most near-term-shaped idea in the whole vision.

### 6.3 Agents draft, humans ratify

Nobody wants to write architecture documents from a blank page, and a platform that requires it will
lose to the status quo. Authorship and accountability must be separate: an agent proposes a document
from the existing baseline, the upstream decisions, and the codebase graph; the persona edits,
challenges, or signs.

Agents may also attach **evidence** to a decision — a blast-radius score, a sandboxed test run — but
evidence never closes a human's decision. It informs one.

### 6.4 The after-the-code half is inside the same graph

§1's second bullet — getting a built feature deployed and adopted — is not a separate product bolted
on after "build". It is the same three capabilities above, run over the sections that describe how the
system *runs*: 07 Deployment View and 11 Risks, accountable to SRE / Ops and consulted by Security /
Compliance ([spec-ontology.md § Section ownership](spec-ontology.md)).

That is what makes it defensible rather than a second feature. A release sign-off is a ratification
like any other, so it goes **stale** the same way: ops signed off against a deployment view that has
since moved, security signed off against a risk register a later feature amended. Deploy pipelines and
change-advisory boards record that a sign-off *happened*; none of them can answer *what it was signed
against, and whether that still holds* — which is exactly §6.1 pointed at the other end of the cycle.

It is also where the bookending in §4 earns its keep: the Business Stakeholder's "is it worth
shipping?" and Customer Success / Marketing's "is the org ready?" are late-engagement decisions that
have no home at all in a model that ends at merge.

## 7. What would make this fail ⟨analysis⟩

Stated plainly, because a vision that can't fail isn't a bet.

| Risk | Why it's serious |
|---|---|
| **Review deadlock** | Twelve personas and a "needs feedback from" relationship defaults to everyone signing everything. This is precisely what killed heavyweight SDLC process. Requires a blocking-edge budget and a deadlock rule — unresolved, see [open-questions.md](open-questions.md) #16 |
| **Documents nobody trusts** | If drafts are mediocre and staleness is noisy, people stop reading and start routing around. The bar for agent-drafted quality is higher than for agent-drafted code, because nobody compiles a document |
| **Ceremony without leverage** | If the graph is filled in but never used to answer a question someone actually had, it's process theater with better tooling |
| **The premise is wrong** | If coding-tool productivity gains do arrive at scale, the constraint moves back to code and this is over-built |
| **The after-code half is already owned** | Deploy pipelines, change-advisory boards, and release-management tools already sit where §6.4 wants to sit, and are entrenched. The claim there is narrow — not "we run your release", but "we can tell you what your sign-off was signed against" — and a narrow claim against an entrenched incumbent is a harder sell than a novel one |
| **Personas are aspirational** | Most teams don't have a named Architect, Security owner, and SRE. A model requiring twelve distinct humans doesn't fit the market it's sold to; roles must collapse gracefully onto few people |

## 8. What the platform is, and is not ⟨thesis⟩

**Is:** the connective substrate for a graph of persona-owned decisions — who owns what, what depends
on what, what went stale, who has to look again.

**Is not:** a coding tool, a documentation wiki, a ticketing system, or an approval inbox. Each of
those is either an executor plugged in underneath, or one edge type within the graph.

The distinction matters commercially. Coding tools compete on code quality per token, a race with
well-funded incumbents and a shrinking moat. The substrate competes on *how much of a delivery cycle
it removes*, which is a different market and is not currently well served.

Where the documents of that substrate *live* — our process on the host only; one product brain and
one **product constitution** (a file set every repo uses) per product; a **repo constitution** in
git for this tree only — is [knowledge-placement.md](knowledge-placement.md). That file is vision,
not a build commitment.

## 9. How this connects to what's actually being built ⟨analysis⟩

Writing something down here does not build or schedule it — **with one exception, as of 2026-08-24.**

The near-term wedge ([status/direction-wedge.md](../status/direction-wedge.md)) is a six-agent code
loop with a human approval gate — narrow, and correct to be narrow. As of
[ADR 0030](../decisions/0030-hosted-web-app-is-the-product-plugin-is-a-support-surface.md) it is a
**hosted** wedge with a local runtime: the product is the web app you sign into, and the plugin/CLI is
what actually executes agents (the hosted app never does —
[ADR 0015](../decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)) and how the platform
reaches a developer in the editor. *(Superseded for where work runs by
[ADR 0149](../decisions/0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md): our servers do all reading and non-code work; the plugin writes code
only — see [architecture/07](../architecture/07-deployment-view.md).)* That ordering follows this section's own logic: personas, shared
approval state, and a decision graph cannot exist in a single-operator local tool.

Two further decisions the same day put the rest of §2's logic into the product's shape:
[ADR 0031](../decisions/0031-the-org-connection-is-the-unit-plugins-are-tool-agnostic-means.md) makes the
**organization connection** the unit — coding tools are interchangeable executors the product attaches
to none of, exactly as §2 and §8 describe — and
[ADR 0032](../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md) routes **all**
authentication through the hosted app, so every run, including a native in-editor one, reports back and
is attributable to a person and an org. Attribution is the precondition for routing anything to a
persona, which is the mechanism §3 depends on. Its relationship to this vision is
that it is building the **executor layer and the evidence layer first**: the agents that would draft
documents, the blast-radius scoring that would compute staleness, the docs↔code bridge that would
carry the realization edge, and an approval inbox whose known schema gaps
([product/approval-model.md](../product/approval-model.md) § What the schema does not have)
are the same fields the document graph needs.

**How the document layer actually stands, reconciled 2026-09-07.** The first slice —
[phase-d/06](../constitution/specs/phase-d/06-onboarding-and-first-run/spec-plan.md)'s guided
first run, whose **Feature Dossier** opens five blocking persona ratification gates and ends on a
Business Stakeholder go/no-go ([ADR 0022](../decisions/0022-feature-dossier-ratification-narrows-r3-for-onboarding-first-run.md))
— grew into a built chain of fifteen units, D1–D15 (specs
[phase-d/10](../constitution/specs/phase-d/10-baseline-object-and-section-entity/spec-plan.md)–[23](../constitution/specs/phase-d/23-the-work-request-and-its-kind/spec-plan.md),
2026-08-29 → 2026-09-07): a stored, per-section, content-hash-versioned **Product Architecture
Baseline** drafted by the input-gated pass ([ADR 0047](../decisions/0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
[ADR 0048](../decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md));
**staleness propagation** — §6.1, [phase-d/12](../constitution/specs/phase-d/12-staleness-propagation/spec-plan.md):
a version bump past a ratification's signed version flags it stale and opens a fresh gate with a
prose-delta review, surfaced and never enforced ([ADR 0039](../decisions/0039-blocking-edges-have-no-budget-staleness-is-surfaced-not-enforced.md));
the **doc↔code realization join** — §6.2 — generalized to product scope as `block_realizations`;
a **release sign-off** gate — §6.4's first form ([phase-d/14](../constitution/specs/phase-d/14-release-signoff/spec-plan.md));
and the typed-packet / admission-boundary / work-request machinery that makes agent→agent
exchange checkable ([ADRs 0099–0104](../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md)).

One narrowing this vision did not predict: **authored section↔section correspondence is cut**
([ADR 0093](../decisions/0093-a-seam-is-a-node-with-one-provider-and-n-consumers-authored-section-correspondence-is-cut.md)) —
a seam is a node with one provider and N consumers, not an edge two humans maintain.
[spec-ontology.md](spec-ontology.md) § *Relationships* records the change; §6.1's staleness now
flows through section version bumps and block/seam inheritance rather than an authored link graph.

**Still not built** is most of what makes §6 *populated* rather than merely possible: no drafting
agents for sections 02/04/06/08/09 (§05 is generated from the block roster), no Security /
Compliance or Customer Success / Marketing persona slots, no stage projections for business
validation or go-to-market — and the join has never been pointed at a customer's product, which
is what [X1](../roadmap/unit-catalog.md) exists to prove. What is built, unit by unit:
[roadmap/unit-catalog.md](../roadmap/unit-catalog.md).

The argument above was arrived at from below, by building and hitting limits — not a retrofit, and the
slice that shipped attached exactly where that argument predicted it would. It is still not a
commitment to build the rest of the graph. The judgment calls are tracked in
[open-questions.md](open-questions.md) #11–#16 and #20. Note that #8 — the deliberately undefined "the
wedge has proven itself" threshold — was the stated gate on all of them, and the slice above shipped
through a spec-level decision without it ever firing.
