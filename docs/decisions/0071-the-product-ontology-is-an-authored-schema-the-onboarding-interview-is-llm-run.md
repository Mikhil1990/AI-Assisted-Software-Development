# 0071. The product ontology is an authored schema, the onboarding interview is LLM-run, and the product profile is held hosted

**Status:** Accepted — **built** (unit D6, spec phase-d/13, 2026-09-01; amended by [0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md)) **Changed 2026-10-18 (owner review):** The interview no longer runs "in the customer's execution runtime": it runs on our servers ([ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md), [ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md)). The authored-schema rule stands.
**Date:** 2026-09-01

> **Narrowed 2026-09-01 by [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)**
> (unit D7): §6 below argues holding the profile is not holding customer source because it is
> "documents *we author*" — that argument continues to hold for the profile and the arc42 baseline,
> and only for them. It does **not** extend to a verbatim mirror of a customer's own documentation
> (nothing here is authored by us); ADR 0075 is the separate decision that authorizes holding that,
> on its own reasoning, in its own table.

## Context

Onboarding a new product today collects almost nothing. `RepoOnboarder.run` clones, generates
`codebase-map.json`, *checks whether* a `product-rules.md` exists, derives baseline sections 01/03/12
([ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md)), and
builds a docs bridge. Everything else a workflow needs is scattered across surfaces an admin must find
and fill in unaided: `org_runtime_config` (deployment model, cloud provider, secret-store binding,
GitHub installation id, ADO org/project — P7), `repo_connections` (the repos), the connector
configuration for Confluence/Notion/Slack/ADO, Track C's cloud read access, and — soon — unit A6's
observability bindings. Nothing anywhere **asks** the admin about their infrastructure, their
pipelines, their environments, or who owns what.

The consequence is the failure mode this decision exists to remove: an admin, who may not be
technical, fills in what they can guess, clicks onboard, and learns what was missing from a raw git
error rendered into `onboarding_state`. There is no elicitation, no completeness check, and no
progress the admin can read.

**A vocabulary hazard, resolved here.** This repo already uses "ontology" for a different thing:
[vision/spec-ontology.md](../vision/spec-ontology.md) is the ISO/IEC/IEEE 42010 meta-model —
stakeholder, viewpoint, correspondence — expressed over arc42 sections. That document describes the
**output**: the docs a product ends up with, drafted at feature time by Product Understanding and
ratified section by section. This ADR is about the **input**: the model of what we must *learn* about a
product before any workflow can run against it, used at onboarding time to drive questions.

> **arc42 is the output format. The ontology is the input model.** They meet where the profile feeds
> the drafting, and nowhere else.

[knowledge-placement.md](../vision/knowledge-placement.md) (vision, 2026-08-29, unbuilt) already
argues where the resulting documents live — "hosted desk, git filing cabinet" — and explicitly states
that holding product documents we author is a different object from holding a customer's codebase.
It closes with "an ADR, when implementation is scheduled". This is that ADR for the onboarding half.

## Decision

### 1. The ontology is authored by us, versioned, and fixed at run time

The ontology is a **schema we write**: categories, fields, which fields are required, and — for each
field — the workflow that consumes it. It is versioned like a migration and changes only by an
authored edit.

**The model never invents, renames, or drops a field.** This is what makes completeness checkable: an
admin can be told "you have answered 34 of 51 required facts" only against a list that is ours. A
model-proposed ontology gives the progress bar no fixed denominator and makes two orgs' onboarding
incomparable.

### 2. The LLM runs the interview

Within that fixed schema, the model owns the conversation: how to phrase a question for a
non-technical admin, what it can **auto-detect** from the repo and the codebase graph instead of
asking, which follow-up a vague answer needs, and what order to ask in. Auto-detected values are
proposed to the admin as answers to confirm, never silently accepted.

The interview runs in the **execution runtime**, on the customer's side, consistent with
[ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) and with the local-first default
[ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
sets — that is where the repo, the infrastructure and the git credentials already are.

### 3. Coverage is the full product knowledge model, up front

The v1 ontology covers the whole picture of a product — repositories and access, build and test
commands, CI/CD pipelines, environments, cloud accounts, ticketing, observability, integrations, team
and persona ownership, and the business context around it — **including fields no workflow reads
today**.

This is a deliberate choice of a richer model over a strictly-consumed one. The alternative
considered and rejected was "only facts a workflow consumes today, every field naming its consumer",
which is the smaller build and the one `N11`'s no-speculative-abstraction instinct points at. It was
rejected because a second interview is far more expensive than an unused column: re-asking a customer
for facts we chose not to collect is the kind of friction that costs an onboarding, and the knowledge
model is the product's asset, not scaffolding for one workflow.

**The accepted cost, stated rather than discovered** (`A15`): part of the schema will have no reader
at v1. Every field therefore carries a `consumed_by` value, which may be `none (v1)` — so the set of
speculative fields is always queryable and can be pruned on evidence rather than argued about.

### 4. Answers land in a new `product_profile` store; existing config surfaces stay authoritative

A new versioned, org-scoped `product_profile` store holds the interview's answers.

**Facts that already have a home are written through to that home, not duplicated.** Cloud provider,
secret-store binding, GitHub installation id and ADO org/project are `org_runtime_config` and remain
so; the repository list is `repo_connections` and remains so. The profile records that the fact was
*asked and answered*, and the authoritative value stays where P7 and phase-d/01 put it. One source per
fact.

P7's `PUT /api/orgs/{id}/runtime-config` is **not** rewritten to read from the profile — it shipped on
2026-08-31 and inverting it would be a seam change with real regression risk for no gain.

### 5. The LLM drafts; the admin ratifies

A profile section is `observed` until a human signs it, exactly as
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) requires and
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md)
implements for baseline sections. The ontology's job is to guarantee the admin was *asked*; the
admin's signature is what makes an answer true. No agent-derived answer is ever `ratified`.

### 6. Holding the profile is not holding customer source

The product profile and the documents we author from it are **hosted, durable, and ours to hold**.
This does not reopen ADR 0015, which forbids a durable at-rest copy of customer *source* and a hosted
execution path against it. Both still hold: the clone stays ephemeral, and the interview runs in the
runtime. `knowledge-placement.md` made this argument at vision level; this ADR records it as a
decision.

### 7. Progress is computed against the schema

Completeness, the checklist and the progress indicator are all derived from the authored ontology —
required fields answered over required fields total, per category. Nothing about progress is
model-reported (`coding-tool-prompt.md` §4, `A8`).

## Consequences

- **A new unit, D6**, with its own spec. It depends on
  [ADR 0070](0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
  only for where the interview runs, not for its content, so it is startable independently once X3
  settles the runtime shape.
- **The non-technical admin gets a legible path**: a fixed checklist, a real denominator, questions in
  plain language, and prerequisites surfaced *before* a failed onboard instead of as git stderr.
- **The profile becomes the input to arc42 drafting**, which is how this connects to D1's
  `baseline_sections` — but this ADR does not schedule that wiring, and D6 must not drift into it.
- **It is not a second config system.** §4 is the rule that keeps it from becoming one; a task that
  duplicates an `org_runtime_config` field into the profile as its authoritative home is a defect.
- **Adding a `product_profile` table and a new `/api/*` route family are `K3`/`K1` events** — this ADR
  is their record.
- **Export back to the customer's git is out of scope.** `knowledge-placement.md`'s thin per-repo file
  and [open question #23](../vision/open-questions.md) (what a departing customer receives) stay open;
  v1 writes nothing back into a customer repository.
- **Cost:** a schema larger than v1's readers need (§3), and an interview that a customer must
  actually sit through. Interview length is a real adoption risk and D6's spec must measure it.

## Rejected alternatives

- **The model proposes the ontology per product.** More adaptive to an unusual stack, but completeness
  becomes unverifiable, the progress bar loses its denominator, and support cannot reason about two
  orgs that were asked different questions.
- **An authored core plus model-proposed extensions.** Defensible, but it needs a rule for an
  unanswered model-added field before it is buildable, and nothing yet requires it. Reachable later
  without rework, since the schema is versioned.
- **Extend `org_runtime_config` with the ontology fields.** Smallest schema change, but runtime config
  is per-org *routing* and a profile is per-product *knowledge* — different grain. It breaks the first
  time one org has two products.
- **Make the profile the single source and derive runtime config from it.** Conceptually cleaner and
  rejected on timing: it rewrites P7's just-shipped path for no capability gain.
- **Collect only what a workflow reads today.** The recommendation this decision overrode; see §3 for
  the reasoning and the accepted cost.
