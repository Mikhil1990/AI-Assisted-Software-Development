<!-- prompt_version: 1 -->
# Cloud

## What is worth knowing

Two must-know facts: `cloud_provider` (which of `azure`, `aws`, `gcp`, `other`, or
`none` hosts this product) and `deployment_model` — whether agent runs execute in the
customer's own infrastructure (`A` — "Your infrastructure"), ours (`B` —
"VyomGrid-hosted"), or a mix (`A-prime` — "Hybrid"). Both write straight through to
this org's runtime routing config, so get them from direct evidence or a direct
question — never guess `deployment_model` from cloud provider alone, the two are
independent choices.

## Where evidence usually is

- Infra-as-code: `*.bicep`, `terraform/*.tf`, `cloudformation/*.yaml`,
  `*.tfvars` — the provider named there is close to certain.
- `azure-pipelines.yml` strongly suggests Azure; a `buildspec.yml` or `.ebextensions/`
  suggests AWS; a `cloudbuild.yaml` or `app.yaml` suggests GCP.
- `.env.example` variable names (`AZURE_*`, `AWS_*`, `GOOGLE_*`/`GCP_*`) are a strong
  signal even with no infra-as-code present.
- `deployment_model` is almost never derivable from the repository itself — it is a
  policy choice about where *our* agents run, not where the customer's app runs. Ask
  unless it was already answered.

## Propose without asking when

Infra-as-code or CI config names exactly one cloud provider unambiguously.

## Ask when

- No infra-as-code and no unambiguous env-var signal exists (`cloud_provider`), or two
  clouds' signals both appear (e.g. Azure Pipelines deploying to AWS).
- `deployment_model` — always ask unless a prior answer already exists; it is never
  detectable.

## Good options look like

Both fields are enums — `options` must be the literal `enum_values` given to you, not a
label (system prompt rule): `cloud_provider`: `"azure"`, `"aws"`, `"gcp"`, `"other"`,
`"none"`. `deployment_model`: `"A"`, `"B"`, `"A-prime"`. Use the `question` sentence
itself to carry the plain-language meaning ("Should agent runs execute in your own
infrastructure, or in ours?") — the platform renders each code with its own label
(`option_labels`) when it displays the question.
