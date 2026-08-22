# Product Vision — why this platform exists

Long-term framing, written 2026-08-22. **Not** the near-term build spec, and nothing here is claimed
as built — for what exists today see [status/current-implementation.md](../status/current-implementation.md)
and [status/direction-wedge.md](../status/direction-wedge.md).

This is the topmost of three vision documents, and answers a different question from the other two:

| Document | Answers |
|---|---|
| **product-vision.md** *(this file)* | **Why** build this at all — the thesis, the bet, and what would prove it wrong |
| [objective.md](objective.md) | **What** the platform is made of — delivery layers, the ~20-agent catalog |
| [spec-ontology.md](spec-ontology.md) | **How** intent is represented and negotiated — the arc42 document layer |

Sections marked **⟨thesis⟩** are the founding argument as stated. Sections marked **⟨analysis⟩** are
consequences and risks drawn out from it — they are reasoning about the thesis, not part of it, and
can be argued with independently.

---

## 1. The problem ⟨thesis⟩

**Coding tools alone have not moved productivity as much as expected.**

The industry's response to "software is slow to build" has been to make *typing code* faster —
completion, chat-in-editor, agentic coders. Those tools work. The gains have still disappointed
relative to the noise, and the reason is that code production was never the binding constraint.

What actually consumes a delivery cycle is everything around the code:

- deciding what should be built, and whether it's worth building now
- getting the people who know different things — product, domain, architecture, security, ops,
  design, QA, business — to agree on what "it" is
- discovering, late and expensively, that a decision made in one area invalidated a decision made in
  another
- re-establishing context that already existed but wasn't written down anywhere retrievable

Making code appear faster leaves every one of these untouched. Worse, it can make them harder: more
code produced against unsettled intent means more rework when the intent settles.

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

## 7. What would make this fail ⟨analysis⟩

Stated plainly, because a vision that can't fail isn't a bet.

| Risk | Why it's serious |
|---|---|
| **Review deadlock** | Twelve personas and a "needs feedback from" relationship defaults to everyone signing everything. This is precisely what killed heavyweight SDLC process. Requires a blocking-edge budget and a deadlock rule — unresolved, see [open-questions.md](open-questions.md) #16 |
| **Documents nobody trusts** | If drafts are mediocre and staleness is noisy, people stop reading and start routing around. The bar for agent-drafted quality is higher than for agent-drafted code, because nobody compiles a document |
| **Ceremony without leverage** | If the graph is filled in but never used to answer a question someone actually had, it's process theater with better tooling |
| **The premise is wrong** | If coding-tool productivity gains do arrive at scale, the constraint moves back to code and this is over-built |
| **Personas are aspirational** | Most teams don't have a named Architect, Security owner, and SRE. A model requiring twelve distinct humans doesn't fit the market it's sold to; roles must collapse gracefully onto few people |

## 8. What the platform is, and is not ⟨thesis⟩

**Is:** the connective substrate for a graph of persona-owned decisions — who owns what, what depends
on what, what went stale, who has to look again.

**Is not:** a coding tool, a documentation wiki, a ticketing system, or an approval inbox. Each of
those is either an executor plugged in underneath, or one edge type within the graph.

The distinction matters commercially. Coding tools compete on code quality per token, a race with
well-funded incumbents and a shrinking moat. The substrate competes on *how much of a delivery cycle
it removes*, which is a different market and is not currently well served.

## 9. How this connects to what's actually being built ⟨analysis⟩

Nothing in this document is built or scheduled by writing it down.

The near-term wedge ([status/direction-wedge.md](../status/direction-wedge.md)) is a six-agent code
loop with a human approval gate — narrow, and correct to be narrow. Its relationship to this vision is
that it is building the **executor layer and the evidence layer first**: the agents that would draft
documents, the blast-radius scoring that would compute staleness, the docs↔code bridge that would
carry the realization edge, and an approval inbox whose known schema gaps
([product/approval-model.md](../product/approval-model.md) § What the schema does not have —
`persona`, `decided_by`, `assigned_to`, `expires_at`, `thread`, `supersedes`) are the same fields the
document graph needs.

That is a real argument, arrived at from below by building and hitting limits — not a retrofit. It is
also not a commitment to build the graph. The judgment calls about pulling any of it forward are
tracked in [open-questions.md](open-questions.md) #11–#16, and the deliberate absence of a "the wedge
has proven itself" threshold (#8) means none of them is due yet.
