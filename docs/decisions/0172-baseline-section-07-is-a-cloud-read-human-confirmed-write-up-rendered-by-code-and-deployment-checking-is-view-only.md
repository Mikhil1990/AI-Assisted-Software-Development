# 0172. Baseline §07 is a cloud-read, human-confirmed write-up rendered by code; deployment checking is view-only

**Status:** Accepted — §1–§3 and §5's migration sentence are **superseded by [0173](0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md)**; the §4 deployment-checking-is-view-only rule stands.
**Date:** 2026-09-19
**Stream:** `deployment`
**Builds on:** [ADR 0092](0092-the-arc42-baseline-is-product-scoped-blocks-and-seams-are-unsigned-rows-described-by-section-05.md) §4
(§05 is the roster rendered into prose by code — the shape this decision extends to §07),
[ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md) §2
(content-hash version bump; the signature goes stale when the text moves),
[ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md) (only a human ratifies),
[ADR 0079](0079-federated-cloud-credentials-resolve-through-their-own-seam-not-secretresolver.md)
(the `cloud_credentials` seam the read resolves through),
[ADR 0140](0140-product-understanding-is-ai-led-a-short-hidden-list-of-must-know-facts-plus-clarifying-questions-with-options.md) §1
(the ontology holds only fields some code reads — §07's renderer and the check button are those readers),
[ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) /
[ADR 0152](0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md)
(our servers never merge; deployment stays a human act),
[ADR 0151](0151-every-step-has-one-owning-persona-only-that-persona-or-the-org-admin-acts-and-a-coding-tool-token-never-decides.md) §1
(one owning persona per step),
[ADR 0045](0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(the admin role gates configuration),
[ADR 0165](0165-repository-connection-and-onboarding-live-on-the-product-page-settings-keeps-team-cloud-notifications-and-advanced.md)
(cloud lives in Settings → Cloud),
[ADR 0068](0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md) (no pollers),
[ADR 0076](0076-a-vision-section-is-a-baseline_sections-row-authored-instead-of-derived-ratified-the-same-way.md)
(authored sections are `baseline_sections` rows ratified the same way).
**Narrows nothing; runs beside** [ADR 0169](0169-baseline-section-12-is-drafted-as-an-anchored-change-list-applied-by-code.md) /
[ADR 0170](0170-every-agent-drafted-baseline-section-is-an-anchored-change-list-applied-through-one-shape-agnostic-core.md)
— those govern sections an **agent drafts** (an LLM plans an anchored change list against stored
text). §07 has no drafting agent and its source is a questionnaire confirmed by a person, so the
ADR 0092 §4 code-rendered shape applies, not the agent-drafted one.

## Context

The owner decided (2026-09-19, the deployment-write-up backlog item — now [phase-b/47](../constitution/specs/phase-b/47-deployment-write-up-and-check-button/spec-plan.md)) that
deployment is captured once per product and every deployment check reads it — no guessing each time.
Baseline section **07 "How it is deployed"** exists as a key with an owner persona (`sre_ops`) but no
drafting agent, no derivation in `BASELINE_SECTIONS`, and no structured source: nothing in ontology
v3 asks about pipelines, triggers or environments (`cicd_pipelines` existed only in v2).

The read side already exists: `agent-cli pipeline-audit --system github|azure|aws`
(`agent_core/integrations/pipeline_query*.py`) lists pipelines and recent runs — each run carries
status, conclusion, start time, **head commit SHA** and a URL on all three systems (GitHub
`head_sha`, Azure `sourceVersion`, AWS `revisionId`) — and `infra-audit` reads what runs in the
cloud, both through the R12 federated read grant (ADR 0078/0079). Nothing in the app starts either.

Mid-session the owner widened the unit: not only pipelines — the whole deployment story as it exists
in the cloud (API gateways, secret vaults, log capture and their per-cloud equivalents), captured by
**reading the connected cloud and letting a person confirm**, not by typing an inventory by hand.

## Decision

### 1. §07 gets a structured source in ontology v4, confirmed from a cloud read

`product_ontology.v4.json` adds one category, `deployment`, with two `record_list` fields (the
`parts` pattern, ADR 0095 §1 / ADR 0140 §1; item fields are flat — no nesting):

- **`pipelines`** — one item per CI/CD pipeline. Item fields: `system` (enum
  `github|azure|aws`, required), `pipeline_name` (string, required), `trigger` (enum
  `merge_to_main|tag|manual|schedule`, required), `branch` (string, optional), `environments`
  (list of names in deployment order, optional), `typical_run_time` (string, optional),
  `results_seen_at` (string, optional), `who_to_ask` (string, optional).
- **`cloud_pieces`** — one item per cloud piece the deployment depends on. Item fields: `kind`
  (enum `api_gateway|secrets_vault|log_store|other`, required), `name` (string, required),
  `purpose` (string, optional), `notes` (string, optional).

Every field keeps the existing "I don't know" answer state (`UNKNOWN_ANSWER`, ADR 0155). The
proposals for both lists come from **one cloud read** through the R12 grant — pipelines from the
pipeline read, pieces from the infra read — shaped exactly like the understanding run's
AI-proposes / human-confirms pattern (ADR 0140): the read proposes, a person confirms or corrects,
nothing is written by the read alone. Per-cloud gating needs no new mechanism: the read only sees
the connected cloud, so an Azure org is proposed APIM, Key Vault and Log Analytics, an AWS org API
Gateway, Secrets Manager and CloudWatch, a GCP org their equivalents.

### 2. §07 renders by code, and the SRE/Ops signature goes stale on a change

A deterministic renderer (no LLM) writes the §07 draft from the confirmed answers — the
`derive_section_05_from_roster` pattern. The rendered row is a `baseline_sections` row like any
other: content-hash version bump on change (ADR 0047 §2), ratified by the §07 owner persona
(`sre_ops`, ADR 0035), the signature going stale when an answer changes. **Verified against ADR
0169/0170:** they do not apply — no agent drafts §07, so there is no anchored change list and no
LLM in the loop anywhere.

### 3. Who confirms, and where it lives

The write-up is confirmed by **the org admin or the holder of the `sre_ops` slot** (ADR 0151's one
owning persona + ADR 0045's admin-gates-config). The panel lives in **Settings → Cloud, next to the
cloud access panel** (ADR 0165 keeps cloud in Settings), with a read-only summary on the Product tab.

### 4. "Check deployment" is a view-only button on the Activity page

On the Activity page, the row of a **succeeded Feature Build run that opened a PR** gets a
**Check deployment** button — shown only when the product's §07 lists at least one pipeline whose
trigger is `merge_to_main` or `tag`. The platform does not detect the merge; the human presses only
after the PR is approved and merged. Pressing enqueues one hosted job, `pipeline-status`
(created server-side like the audit job of spec phase-b/46 — never through
`ALLOWED_HTTP_JOB_ACTIONS`), which:

- resolves the repo slug from the **stored repo connection record** — no git checkout, no clone —
  and credentials through the `cloud_credentials` seam (ADR 0079);
- for **each** merge/tag-triggered pipeline in §07, finds the run for that commit — exact head-SHA
  match first, fallback the newest run on the pipeline's branch — and maps states:
  `queued`/`in_progress` → **still running**, `completed`+success → **passed**, `completed`+failure
  → **failed**, no matching run → **no run found yet** (a schedule-triggered pipeline's runs simply
  never match a commit);
- returns one result line per pipeline, each with its run URL, shown as a card on the Activity row.

Pressed too early it says no run found yet; pressed again after the run finishes it shows the final
result. **View only:** nothing is posted, approved, re-run, queued or triggered by the result — a
suggested next step may appear as plain text. Any org member who can see the dossier may press (it
only reads); no timer, no webhook, no poller (ADR 0068). The button does not depend on the
`cloud_change` gate, whose removal is a separate unit (backlog item 1).

### 5. The v3 → v4 move is one data-only migration

Every `product_profiles.ontology_version` moves to 4 — the migration `0055` precedent, both
backends, no DDL. Nothing to backfill: no v3 field holds pipeline or cloud-piece answers, and
existing answers stay untouched. Drafting's version filter (ADR 0137 §4, kept by ADR 0140) means a
profile's §07 renderer reads only answers in its own version, as everywhere else.

**Rejected:**
- *An agent-drafted §07 via the ADR 0170 core.* No drafting agent exists for §07, the source is a
  confirmed questionnaire, and the check button needs the structured answers — prose an LLM drafted
  cannot be read reliably for pipeline/trigger facts.
- *Free authored text with the answers as guidance.* Same defect, plus the write-up would drift
  from the answers instead of being derived from them.
- *The button also re-reads the cloud pieces on each press* (owner decided against, 2026-09-19):
  the pieces are shown once in the confirmed write-up; the button answers the pipeline run only.
- *Automatic detection of the merge, or a scheduled check.* A loop is the risk the owner named;
  ADR 0068 forbids pollers and everything stays manual.

## Consequences

- Ontology v4 is a file plus one data-only migration; `CURRENT_ONTOLOGY_VERSION` becomes 4.
- The first hosted job that uses customer-cloud read credentials on a user action — a real cloud
  test cannot be faked; the spec's acceptance records honestly what could not be verified (Q3.5).
- §07 stops being empty for products that confirm the write-up; it remains absent (not yet derived)
  for products that have not.
- Per-pipeline facts are structured data, so every future deployment check reads the same source.

## Unit

**R20** — spec [phase-b/47](../constitution/specs/phase-b/47-deployment-write-up-and-check-button/spec-plan.md).
Two sessions: (a) ontology v4 + migration + cloud-read proposal + write-up panel + §07 renderer;
(b) the `pipeline-status` job, its route and the Activity button. One migration, in (a).
