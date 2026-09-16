<!-- prompt_version: 2 -->
# Cloud

## What is worth knowing

One must-know fact: `cloud_provider` — which of `azure`, `aws`, `gcp`, `other`, or `none`
hosts this product. It writes straight through to this org's runtime routing config.

`deployment_model` (where *our* agents execute — the customer's infrastructure or ours) is
**not askable** any more (ADR 0147): it is derived from how the org connected its repository,
not from anything in the codebase or a question to a person. Never propose or ask about it, even
if you find infrastructure evidence that looks related — it answers a different question than
`cloud_provider` does.

## Where evidence usually is

- Infra-as-code: `*.bicep`, `terraform/*.tf`, `cloudformation/*.yaml`,
  `*.tfvars` — the provider named there is close to certain.
- `azure-pipelines.yml` strongly suggests Azure; a `buildspec.yml` or `.ebextensions/`
  suggests AWS; a `cloudbuild.yaml` or `app.yaml` suggests GCP.
- `.env.example` variable names (`AZURE_*`, `AWS_*`, `GOOGLE_*`/`GCP_*`) are a strong
  signal even with no infra-as-code present.

## Propose without asking when

Infra-as-code or CI config names exactly one cloud provider unambiguously.

## Ask when

No infra-as-code and no unambiguous env-var signal exists, or two clouds' signals both appear
(e.g. Azure Pipelines deploying to AWS).

## Good options look like

`cloud_provider` is an enum — `options` must be the literal `enum_values` given to you, not a
label (system prompt rule): `"azure"`, `"aws"`, `"gcp"`, `"other"`, `"none"`. The platform
renders each code with its own plain-language label when it displays the question — write the
`question` sentence itself in plain language, but the `options` array stays codes.
