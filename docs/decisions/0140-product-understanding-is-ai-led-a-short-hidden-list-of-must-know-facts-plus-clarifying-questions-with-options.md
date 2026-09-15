# 0140. Product understanding is AI-led: a short hidden list of must-know facts, plus clarifying questions with options

**Status:** Accepted
**Date:** 2026-09-15
**Supersedes:** [ADR 0137](0137-profile-questionnaire-v3-drops-persona-owners-and-asks-only-what-something-uses.md)
(its v3 is replaced by the v3 defined here; not built)
**Amends:** [ADR 0071](0071-the-product-ontology-is-an-authored-schema-the-onboarding-interview-is-llm-run.md)
(the ontology stays authored but shrinks to what something reads; the interview may also ask questions
outside it), [ADR 0095](0095-the-onboarding-interview-learns-repository-roles-and-per-repo-build-and-test.md) §2
(`repositories` becomes `parts`), [ADR 0134](0134-the-product-location-shows-four-understanding-stages-each-with-one-next-action-and-a-human-review-entry-point.md)
§1 and §2 (what *Confirmed* means; per-category sign-off is removed)
**Upholds:** [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)
(only a person confirms), [ADR 0037](0037-persona-slots-are-admin-assigned-display-is-open-to-all.md)/[0050](0050-persona-slot-assignment-replaces-self-service-claiming-with-admin-assignment.md)
(persona owners are assigned, never asked), [ADR 0077](0077-one-product-profile-per-org-auto-provisioned-org-is-the-product-boundary.md)
**Companion ADRs:** [0139](0139-settings-repos-is-declare-connect-and-read-the-admin-states-how-many-repos-make-the-product.md),
[0141](0141-product-shows-a-parts-tree-understanding-re-runs-on-a-click-or-a-new-repo-never-on-a-push.md).

## Context

The Product page shows the v2 questionnaire as 12 categories and 43 rows. 24 of the 43 fields are read
by nothing. The user's verdict: "so many rows, what's the point". Sometimes the README already
answers everything; sometimes more information is needed. The user wants the AI to work out what it
still doesn't know and ask about only that, with options, "not some list", for every category.

The user first chose to drop the fixed list entirely. After being shown what that breaks, they chose
to keep a short hidden list and let the AI handle everything else. What would break: about 19 answers
feed working code (import order, the cloud and ticketing integrations, `org_runtime_config`
write-through, §01/03/12 drafting), and *Confirmed* would come to mean "the AI says so". They also
asked that the AI's questioning guidance live in **skill files**, and that the model run on GLM 5.3
Flash **without rigid limits at this stage**, because "this is the most important part".

## Decision

### 1. The ontology shrinks to must-know facts, and nobody sees it as rows

`product_ontology.v3.json` keeps **only fields some code reads**. The rows are never rendered.

| Field | Required | Filled by |
|---|---|---|
| `parts` (record_list: `repo_url`, `path`, `role` = `backend｜frontend｜database｜other`, `build_command`, `test_command`) | yes | AI proposal from each repo's read, confirmed in the parts tree (ADR 0141) |
| `cloud_provider`, `deployment_model` | yes | AI proposal / question; write through to `org_runtime_config` (admin-only, unchanged) |
| `observability_provider` | yes | AI proposal / question |
| `ticketing_system` | yes | AI proposal / question |
| `product_name`, `product_description` | yes | AI proposal from README/code, confirmed by a person |
| `primary_language`, `alerting_channel`, `slack_workspace`, `notification_channel`, `confluence_space`, `notion_workspace` | no | AI proposal when evidence exists; asked only if the AI has a doubt worth a question |
| `repo_access_model`, `github_installation_id`, `ado_organization`, `ado_project`, `cloud_secret_binding` | no | **Written by the connect flows only — never asked** |

Everything else in v2 is **dropped**, including `persona_owners` (ADR 0137's reason stands),
`repo_urls` and `monorepo_or_polyrepo` (the connections and the parts tree answer them), and the
product-level build/test fields (a whole-repo part with `path` = `""` covers a monorepo). Every stored
profile moves to v3 by a data migration. Answers to dropped keys stay in the table and **are not
passed to drafting** (ADR 0137 §4's version filter, kept).

**Completeness stays a pure count over v3's required fields** (ADR 0071 VD7 holds): a required fact
counts when a person has answered or confirmed it.

### 2. Clarifying questions are AI-written, stored, and answered with options

Beyond the must-know facts, the AI **asks whatever it is genuinely unsure about** that would change
how it describes the product. A question has a plain sentence, 2–5 options, and always an **"Other"**
(free text) and an **"I don't know"**. It records which repos and which evidence it came from. A
question that fills a must-know fact names that fact's key, and its answer is written to
`product_profile_answers`. Any other answer is stored with its question and **passed to drafting as
product input** (the same place profile answers go, ADR 0135).

Questions are asked at three moments:
- **per repo**, after that repo's first read: what this repo's parts are and anything the README
  and code leave unclear;
- **across repos**, once every declared repo is read (ADR 0139 §4): how the repos connect to each
  other;
- **on a new repo added later**: how it fits the product that is already understood, asked against
  the stored product knowledge (answers, blocks, seams, drafted sections). Existing repos are not
  re-read (ADR 0141).

### 3. What the AI knows to ask comes from skill files

Questioning guidance lives in **authored markdown skill files, one per topic**, under
`agent_core/prompts/onboarding_interview/skills/`. Each file says what is worth knowing about the
topic, where evidence usually is (files, config, README headings), when evidence is enough to
propose without asking, and what good options look like. Topics: repositories & parts, how repos
connect, delivery (CI/CD and environments), cloud, observability, ticketing, product & business
context, team tools (chat and docs), data & compliance. Each carries a `prompt_version`. These are
**prompt files, not a new skill system**: they are not ADR 0112 per-agent compiled skills, and they
are not plugin skills.

### 4. Model and budget: GLM 5.3 Flash, loose on purpose

The interview is **class D** (document drafting for human ratification, ADR 0069/0119):
`accounts/fireworks/models/glm-5p3-flash`. For this unit the budget is **deliberately generous**: the
turn bound rises from 8 to 40, and each call gets 12000 max tokens. A reply cut off by the provider
still raises (ADR 0132). No per-org spend cap is added. Tightening is a later decision, to be made
from `model_pass_telemetry` data, not guessed now.

### 5. *Confirmed* is redefined, and category sign-off is removed

The *Confirmed by your team* stage (ADR 0134 §1) now means **every v3 required fact is answered or
confirmed by a person, no clarifying question is left open (answered or dismissed by a person), and
every drafted architecture section is signed**. The per-category sign-off approvals are **removed**:
answering is the person's decision (ADR 0134 §3 already says confirming a guess *is* answering).
Profile answers are no longer shown as a list on Product. Product shows a queue of open questions
(ADR 0141).

## Rejected

- *No fixed facts at all* (the user's first choice, withdrawn once they saw what it breaks): the
  import order, integrations and write-through lose a stable place to read from, and *Confirmed*
  becomes the model's own report, which contradicts ADR 0035 and ADR 0071 VD7.
- *Keep v2 and only hide unanswered rows*: the 24 unused fields still gate nothing yet still get asked.
- *ADR 0137's v3*: it removes one field and keeps the list-shaped UI the user rejected.
- *One big prompt instead of skill files*: the user asked for per-topic files so guidance can be
  edited topic by topic without touching the loop.
- *A cheaper model or tight turn cap now*: the user ruled it out for this stage; there is no usage
  data yet to size it.

## Consequences

- Two migrations across two sessions: the v3 data move (no DDL), and a new `product_questions`
  table (question, options, chosen option / free text, status `open｜answered｜dismissed`, the
  fact key if any, source repo ids, moment `repo｜cross_repo｜new_repo`, who answered).
- `onboarding_interview.py` is rewritten around the three moments. `detect_answers` (deterministic)
  stays as the first source of evidence.
- ADR 0134 §2's next actions change: *Review profile answers* / *Sign the profile* become
  **Answer questions**. The architecture sign-off action is unchanged.
- The backlog item for ADR 0137 is withdrawn. The item for ADR 0138 (one vision link) is unaffected.
